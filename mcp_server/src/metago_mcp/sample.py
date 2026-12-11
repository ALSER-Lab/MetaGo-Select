"""Rank the bacteria and genomes to search first for one sample, and write the files downstream tools read.

Order of evidence used to raise a species (a lack of evidence never removes one; it stays in the last tier):
  0 user       the user named it
  1 pubmed     PubMed papers tag the matched syndrome together with this species
  2 genus      the species has no MeSH heading of its own, so its genus's papers stand in (tier 3 at most)
  3 catalog    no syndrome matched; the catalog's own sample records mention the symptom
  4 llm        suggested by the language model; unverified
  - look_alike moved up to sit with an easily confused species
"""

from __future__ import annotations

import csv
import hashlib
import json
import re
from pathlib import Path
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field

from .catalog import Catalog
from .knowledge import Knowledge, Link, knowledge_files, normalize
from .store import Store, UserError, now, write_json

RULES_VERSION = 2
GENOMES_PER_TIER = {1: 3, 2: 2, 3: 1}
LEVEL_NAMES = {0: "user", 1: "pubmed", 2: "genus", 3: "catalog", 4: "llm"}


class Suggestion(BaseModel):
    model_config = ConfigDict(extra="forbid")
    species: str
    reason: Annotated[str, Field(min_length=3)]


class SampleRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    description: Annotated[str, Field(description="The sample in a sentence, as the user gave it.")] = ""
    host: Literal["human", "any"] | None = None
    symptoms: Annotated[list[str], Field(description="Phrases: the user's own words AND medical terms for them, "
                                                    "e.g. ['burning when I pee', 'dysuria', 'urinary tract infection'].")] = []
    organisms: Annotated[list[str], Field(description="Species the user suspects. They go to tier 1.")] = []
    genome_quality: Literal["complete_first", "any"] | None = None
    official_reference: Literal["prefer", "ignore"] | None = None
    llm_suggestions: Annotated[list[Suggestion], Field(
        description="Your own extra species, only if the data-backed result misses something. Marked unverified, tier 2 at best.")] = []
    optional_fields: Annotated[list[str], Field(
        description="Mandatory fields the user asked to treat as optional for this search.")] = []


def tier_for(link: Link, top: int) -> int | None:
    """Tier from PubMed support. top = most papers any catalog species has with this syndrome."""
    n, share = link.papers_both, link.share
    if top and (n / top >= 0.25 or (share >= 0.10 and n >= 20)):
        return 1
    # Volume alone is not enough: a much-studied species gets some papers on almost anything.
    if top and (n / top >= 0.03 or (share >= 0.02 and n >= 5)):
        return 2
    if n >= 5:
        return 3
    return None


class Candidate:
    def __init__(self, taxid: int, tier: int, level: int, reason: str, papers: int | None = None, share: float | None = None):
        self.taxid, self.tier, self.level, self.reasons = taxid, tier, level, [reason]
        self.papers, self.share, self.look_alike = papers, share, ""

    def offer(self, tier: int, level: int, reason: str, papers: int | None = None, share: float | None = None):
        if (tier, level) < (self.tier, self.level):
            self.tier, self.level = tier, level
            self.papers, self.share = papers, share
            self.reasons.insert(0, reason)
        elif reason not in self.reasons:
            self.reasons.append(reason)


def _papers_total(knowledge: Knowledge) -> dict[int, int]:
    path = knowledge.config.knowledge_dir / "pubmed_taxa.csv"
    if not path.exists():
        return {}
    with path.open() as stream:
        return {int(r["taxid"]): int(r["papers_total"]) for r in csv.DictReader(stream)}


def _ranking_id(request: SampleRequest, catalog: Catalog, knowledge: Knowledge) -> str:
    digest = hashlib.sha256()
    digest.update(json.dumps(request.model_dump(), sort_keys=True).encode())
    digest.update(catalog.version()["sha256"].encode())
    for path in knowledge_files(knowledge.config):
        digest.update(path.name.encode() + path.read_bytes())
    digest.update(f"{RULES_VERSION}:{knowledge.config.match_cutoff}:{knowledge.embedder.name}".encode())
    return "s" + digest.hexdigest()[:11]


def rank_sample(store: Store, catalog: Catalog, knowledge: Knowledge, request: SampleRequest) -> dict:
    species = catalog.species()
    fields = {f["name"]: f for f in knowledge.fields["fields"]}
    unknown = set(request.optional_fields) - set(fields)
    if unknown:
        raise UserError(f"Unknown field(s): {', '.join(sorted(unknown))}. Fields: {', '.join(fields)}.")
    given = {"host": request.host, "symptoms": request.symptoms, "organisms": request.organisms,
             "genome_quality": request.genome_quality, "official_reference": request.official_reference}
    missing = [n for n, f in fields.items()
               if f["mandatory"] and n not in request.optional_fields and not given.get(n)]
    host = request.host or fields["host"]["default"]
    quality = request.genome_quality or fields["genome_quality"]["default"]
    official = request.official_reference or fields["official_reference"]["default"]
    follow_ups: list[str] = []
    if missing:
        follow_ups.append("Missing: " + ", ".join(f"{n} ({fields[n]['description']})" for n in missing)
                          + ". The search ran anyway; adding them would sharpen it.")
    if not knowledge.links:
        follow_ups.append("The PubMed syndrome table is not built yet, so symptoms could not be linked to bacteria.")

    candidates: dict[int, Candidate] = {}

    def offer(taxid: int, tier: int, level: int, reason: str, papers=None, share=None):
        if taxid in candidates:
            candidates[taxid].offer(tier, level, reason, papers, share)
        else:
            candidates[taxid] = Candidate(taxid, tier, level, reason, papers, share)

    # 0. Organisms the user named.
    for name in request.organisms:
        taxid = catalog.resolve(name)
        if taxid is None:
            follow_ups.append(f"'{name}' is not in the catalog, so it cannot be searched here.")
        else:
            offer(taxid, 1, 0, "named by the user")

    # 1-2. Syndromes, then PubMed links to bacteria.
    matches = knowledge.match(request.symptoms) if request.symptoms else []
    matched = []
    for result in matches:
        for sid in result["accepted"]:
            if sid not in matched:
                matched.append(sid)
        if result.get("too_general"):
            follow_ups.append(f"'{result['phrase']}' is too general to point to a syndrome on its own. The sample type "
                              "(throat swab, urine, blood, ...) or other symptoms would narrow it.")
        elif not result["accepted"]:
            best = result["matches"][0] if result["matches"] else None
            follow_ups.append(f"'{result['phrase']}' matched no known syndrome"
                              + (f" (closest: {knowledge.syndromes[best['syndrome']].mesh}, {best['score']})" if best else "")
                              + ". Try a medical term for it.")
    out_of_scope = [s for s in matched if knowledge.syndromes[s].scope != "bacteria"]
    for sid in out_of_scope:
        syndrome = knowledge.syndromes[sid]
        follow_ups.append(f"{syndrome.mesh} is usually caused by a {syndrome.scope}. This catalog holds bacteria only, "
                          "so that cause cannot appear here; bacteria below are for a bacterial cause or co-infection.")
    bacterial = [s for s in matched if knowledge.syndromes[s].scope == "bacteria"]
    totals = _papers_total(knowledge)
    outside: list[str] = []
    for sid in bacterial:
        mesh = knowledge.syndromes[sid].mesh
        links = knowledge.links.get(sid, [])
        in_catalog = [l for l in links if l.level == "species" and int(l.taxid) in species]
        top = max((l.papers_both for l in in_catalog), default=0)
        for link in in_catalog:
            tier = tier_for(link, top)
            if tier:
                offer(int(link.taxid), tier, 1, f"{mesh}: {link.papers_both:,} PubMed papers ({link.share:.1%} of its papers)",
                      link.papers_both, round(link.share, 4))
        # A genus heading also counts papers filed under its named species, so only the papers left after
        # subtracting those can stand in for species without a heading of their own.
        named = {}
        for link in (l for l in links if l.level == "species"):
            if int(link.taxid) in species:
                genus = species[int(link.taxid)].genus_taxid
                named[genus] = named.get(genus, 0) + link.papers_both
        for link in (l for l in links if l.level == "genus"):
            rest = link.papers_both - named.get(int(link.taxid), 0)
            residual = Link(link.syndrome_id, "genus", link.taxid, link.name, rest, link.papers_taxon, link.papers_syndrome)
            if rest > 0 and tier_for(residual, top) in (1, 2):
                for sp in species.values():
                    # Unnamed "sp." taxa are left out: papers cannot be about them.
                    if (sp.genus_taxid == int(link.taxid) and totals.get(sp.taxid, 0) == 0
                            and " sp." not in f"{sp.name} " and not sp.name.endswith(" sp")):
                        offer(sp.taxid, 3, 2, f"{mesh}: no papers name this species; {rest:,} papers on its genus "
                                              f"{link.name} name no catalog species", rest, None)
        for link in (l for l in links if l.level == "outside_catalog"):
            if tier_for(link, top) == 1:
                outside.append(f"{link.name} ({mesh}, {link.papers_both:,} papers)")
    if outside:
        follow_ups.append("Likely causes with no genomes in this catalog, so they cannot be searched here: "
                          + "; ".join(outside) + ".")

    # 3. No syndrome matched: fall back to the catalog's own sample records.
    if not bacterial and not request.organisms and request.symptoms:
        vocabulary = catalog.vocabulary()
        words = sorted({v for v in vocabulary for p in request.symptoms if re.search(rf"\b{re.escape(v)}\b", normalize(p))})
        for taxid, n, _ in catalog.direct_evidence(words):
            offer(taxid, 2, 3, f"{n} genomes whose own sample records mention {', '.join(words)}")
        if words:
            follow_ups.append(f"No syndrome matched, so this used the catalog's own records for: {', '.join(words)}. "
                              "That evidence is weak; more symptoms or the sample type would help.")

    # 4. The language model's own suggestions: unverified, tier 2 at best.
    for suggestion in request.llm_suggestions:
        taxid = catalog.resolve(suggestion.species)
        if taxid is None:
            follow_ups.append(f"Suggested '{suggestion.species}' is not in the catalog.")
        else:
            offer(taxid, 2, 4, f"model suggestion (unverified): {suggestion.reason}")

    # Host: species never recorded in humans leave the early tiers.
    if host == "human":
        dropped = [t for t in candidates if not species[t].human]
        for taxid in dropped:
            del candidates[taxid]
        if dropped:
            follow_ups.append(f"{len(dropped)} species with no record in humans were left in the last tier.")

    # Look-alikes share a tier, so their reads compete in the same search.
    for taxid in list(candidates):
        for other in knowledge.group_of(taxid):
            if other != taxid and other in species:
                tier = candidates[taxid].tier
                if other not in candidates or candidates[other].tier > tier:
                    reason = f"kept with {species[taxid].name} ({knowledge.group_name(taxid)}: easily confused)"
                    if other in candidates:
                        candidates[other].offer(tier, 5, reason)
                    else:
                        offer(other, tier, 5, reason)
                        candidates[other].look_alike = knowledge.group_name(taxid)

    ordered = sorted(candidates.values(), key=lambda c: (c.tier, c.level, -(c.papers or 0), species[c.taxid].name))
    position = {c.taxid: i for i, c in enumerate(ordered)}
    genomes = catalog.best_genomes({c.taxid: GENOMES_PER_TIER[c.tier] for c in ordered}, quality, official)
    total = catalog.version()["genomes"]
    in_tiers = catalog.genomes_in([c.taxid for c in ordered])
    if not ordered:
        follow_ups.append("Nothing could be raised above the last tier, so downstream tools will search everything.")

    ranking_id = _ranking_id(request, catalog, knowledge)
    result = {
        "ranking_id": ranking_id, "created": now(), "rules_version": RULES_VERSION, "request": request.model_dump(),
        "applied": {"host": host, "genome_quality": quality, "official_reference": official,
                    "missing_mandatory": missing, "optional_by_request": request.optional_fields},
        "matches": matches, "matched_syndromes": [{"id": s, "mesh": knowledge.syndromes[s].mesh,
                                                   "scope": knowledge.syndromes[s].scope} for s in matched],
        "candidates": [{
            "tier": c.tier, "ncbi_taxid": c.taxid, "species": species[c.taxid].name,
            "genus_taxid": species[c.taxid].genus_taxid, "genus": species[c.taxid].genus,
            "evidence_level": c.level if c.level <= 4 else None,
            "evidence": LEVEL_NAMES.get(c.level, "look_alike"), "reason": "; ".join(c.reasons),
            "pubmed_papers": c.papers, "pubmed_share": c.share, "catalog_genomes": species[c.taxid].genomes,
        } for c in ordered],
        "genomes": sorted(({**g, "tier": candidates[g["taxid"]].tier, "species": species[g["taxid"]].name} for g in genomes),
                          key=lambda g: (g["tier"], position[g["taxid"]])),
        "filtered": {"catalog_genomes": total, "genomes_in_tiered_species": in_tiers,
                     "share_of_catalog": round(in_tiers / total, 4) if total else None,
                     "per_tier": {t: catalog.genomes_in([c.taxid for c in ordered if c.tier == t]) for t in (1, 2, 3)}},
        "follow_ups": follow_ups,
        "data": {"catalog": catalog.version(), "pubmed": knowledge.pubmed_meta,
                 "embedding_model": knowledge.embedder.name, "match_cutoff": knowledge.config.match_cutoff},
    }
    write_json(store.config.rankings_dir / f"{ranking_id}.json", result)
    return summary(result)


def summary(result: dict) -> dict:
    tiers = []
    for t in (1, 2, 3):
        rows = [c for c in result["candidates"] if c["tier"] == t]
        if rows:
            tiers.append({"tier": t, "species": [
                {"name": c["species"], "taxid": c["ncbi_taxid"], "evidence": c["evidence"], "reason": c["reason"][:160]}
                for c in rows[:25]], "more": max(0, len(rows) - 25),
                "genomes_picked": sum(1 for g in result["genomes"] if g["tier"] == t)})
    return {"ranking_id": result["ranking_id"],
            "matched_syndromes": [f"{m['mesh']} ({m['scope']})" for m in result["matched_syndromes"]],
            "tiers": tiers, "last_tier": "everything else in the downstream tool's own database",
            "filtered": result["filtered"], "follow_ups": result["follow_ups"],
            "note": "Tell the user the tiers with reasons, then every follow-up. A ranking is a search order, not a diagnosis."}


def load_result(store: Store, ranking_id: str) -> dict:
    if not re.fullmatch(r"s[0-9a-f]{11}", ranking_id):
        raise UserError("That is not a sample ranking ID (they look like s1a2b3c4d5e6).")
    path = store.config.rankings_dir / f"{ranking_id}.json"
    if not path.exists():
        raise UserError(f"No sample ranking {ranking_id}. Run rank_sample first.")
    return json.loads(path.read_text())


def export_candidates(store: Store, ranking_id: str) -> dict:
    result = load_result(store, ranking_id)
    folder = store.config.exports_dir / ranking_id
    folder.mkdir(parents=True, exist_ok=True, mode=0o700)
    columns = ["tier", "ncbi_taxid", "species", "genus_taxid", "genus", "evidence_level", "evidence", "reason",
               "pubmed_papers", "pubmed_share", "catalog_genomes"]
    with (folder / "candidates.tsv").open("w", newline="") as stream:
        writer = csv.writer(stream, delimiter="\t", lineterminator="\n")
        writer.writerow(columns)
        for c in result["candidates"]:
            writer.writerow([_cell(c[k]) for k in columns])
        writer.writerow(["rest", "*", "everything else in your reference database", "", "", "", "", "searched last", "", "", ""])
    with (folder / "genomes.tsv").open("w", newline="") as stream:
        writer = csv.writer(stream, delimiter="\t", lineterminator="\n")
        writer.writerow(["tier", "ncbi_taxid", "species", "accession", "assembly_level", "official_reference", "reference_score"])
        for g in result["genomes"]:
            writer.writerow([g["tier"], g["taxid"], _cell(g["species"]), g["accession"], g["level"],
                             str(g["official_reference"]).lower(), _cell(g["score"])])
    context = {k: result[k] for k in ("ranking_id", "created", "rules_version", "request", "applied", "matched_syndromes",
                                      "matches", "filtered", "follow_ups", "data")}
    context["files"] = {
        "candidates.tsv": "One row per species to search early, by tier. ncbi_taxid is the key for Kraken 2, Bracken and Metalign.",
        "genomes.tsv": "The best catalog genomes (GenBank GCA accessions) per species. Your database may hold other genomes "
                       "of the same species (for example RefSeq GCF); match on ncbi_taxid if accessions differ.",
        "rest": "Anything not listed is searched last, against your full database.",
    }
    write_json(folder / "context.json", context)
    return {"folder": str(folder), "files": sorted(p.name for p in folder.iterdir()),
            "species": len(result["candidates"]), "genomes": len(result["genomes"])}


def _cell(value) -> str:
    """Keep TSV cells on one line and stop spreadsheet apps treating text as a formula."""
    if value is None:
        return ""
    text = re.sub(r"[\t\r\n]+", " ", str(value))
    return "'" + text if text[:1] in "=+-@" else text
