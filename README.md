# MetaGo-Select

# 1. Clone the repo
git clone https://github.com/ALSER-Lab/MetaGo-Select.git
cd MetaGo-Select

# 2. Create environment files
# Backend
cp Backend/.env.example Backend/.env
# Fill in your values in Backend/.env

# Frontend
cp frontend/.env.example frontend/.env.local
# Fill in your values in frontend/.env.local

# 3. Run with Docker
cd Backend
docker compose up --build