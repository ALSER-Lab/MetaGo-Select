import json

import anyio
from mcp import Client

from metago_mcp.server import build


def test_tools_over_mcp(config, files, recipe):
    async def talk():
        async with Client(build(config)) as client:
            tools = {t.name: t for t in (await client.list_tools()).tools}
            assert set(tools) == {"add_dataset", "overview", "profile_dataset", "define_column", "run_query", "rank", "adjust_rank", "explain_rank", "export_tiers",
                          "describe_catalog", "match_symptoms", "rank_sample", "export_candidates"}

            async def call(tool_name, **arguments):
                return json.loads((await client.call_tool(tool_name, arguments)).content[0].text)

            assert (await call("add_dataset", source=str(files / "genomes.csv")))["dataset"] == "genomes"
            assert (await call("add_dataset", source=str(files / "more.csv")))["dataset"] == "more"
            assert "Only SELECT" in (await call("run_query", sql="DROP VIEW genomes"))["error"]
            assert len((await call("overview"))["datasets"]) == 2
            text = (await client.call_tool("overview", {})).content[0].text
            assert "\n" not in text and '": ' not in text  # compact
            result = await call("rank", recipe=recipe)
            moved = await call("adjust_rank", ranking_id=result["ranking_id"], changes={"moves": [
                {"groups": ["Salmonella enterica"], "to_tier": 1, "place": "start", "reason": "user asked", "basis": "user"}]})
            assert moved["top"][0]["id"] == "GCA_000000004.1"
            assert result["top"][0]["id"] == "GCA_000000003.1"
            assert (await call("explain_rank", ranking_id=result["ranking_id"], genome="GCA_000000003.1"))["position"] == 1
            assert "tier1_accessions.txt" in (await call("export_tiers", ranking_id=result["ranking_id"]))["files"]

    anyio.run(talk)
