#!/bin/bash
# ============================================
# Script Setup Secrets di Google Secret Manager
# ============================================

set -e

# Colors
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
RED='\033[0;31m'
NC='\033[0m'

PROJECT_ID="${GCP_PROJECT_ID:-}"

print_step() {
    echo -e "\n${GREEN}▶ $1${NC}"
}

print_warning() {
    echo -e "${YELLOW}⚠ $1${NC}"
}

print_success() {
    echo -e "${GREEN}✓ $1${NC}"
}

# Check project
if [ -z "$PROJECT_ID" ]; then
    echo "Masukkan Project ID:"
    read PROJECT_ID
    export GCP_PROJECT_ID=$PROJECT_ID
fi

gcloud config set project $PROJECT_ID

print_step "Setting up secrets di Secret Manager..."

# Check if .env exists
if [ ! -f .env ]; then
    print_warning ".env file tidak ditemukan"
    echo "Buat file .env dengan format:"
    echo "SUPABASE_URL=https://xxx.supabase.co"
    echo "SUPABASE_ANON_KEY=xxx"
    echo "SUPABASE_SERVICE_ROLE_KEY=xxx"
    echo "SECRET_KEY=xxx"
    exit 1
fi

# Read .env file
source .env

# Create secrets
print_step "Creating secrets..."

if [ -n "$SUPABASE_URL" ]; then
    echo "$SUPABASE_URL" | gcloud secrets create supabase-url --data-file=- 2>/dev/null || \
    echo "$SUPABASE_URL" | gcloud secrets versions add supabase-url --data-file=-
    print_success "supabase-url created/updated"
fi

if [ -n "$SUPABASE_ANON_KEY" ]; then
    echo "$SUPABASE_ANON_KEY" | gcloud secrets create supabase-anon-key --data-file=- 2>/dev/null || \
    echo "$SUPABASE_ANON_KEY" | gcloud secrets versions add supabase-anon-key --data-file=-
    print_success "supabase-anon-key created/updated"
fi

if [ -n "$SUPABASE_SERVICE_ROLE_KEY" ]; then
    echo "$SUPABASE_SERVICE_ROLE_KEY" | gcloud secrets create supabase-service-key --data-file=- 2>/dev/null || \
    echo "$SUPABASE_SERVICE_ROLE_KEY" | gcloud secrets versions add supabase-service-key --data-file=-
    print_success "supabase-service-key created/updated"
fi

if [ -n "$SECRET_KEY" ]; then
    echo "$SECRET_KEY" | gcloud secrets create secret-key --data-file=- 2>/dev/null || \
    echo "$SECRET_KEY" | gcloud secrets versions add secret-key --data-file=-
    print_success "secret-key created/updated"
else
    print_warning "SECRET_KEY tidak ada, generate baru..."
    SECRET_KEY=$(python3 -c "import secrets; print(secrets.token_urlsafe(32))")
    echo "$SECRET_KEY" | gcloud secrets create secret-key --data-file=- 2>/dev/null || \
    echo "$SECRET_KEY" | gcloud secrets versions add secret-key --data-file=-
    print_success "secret-key generated and created"
fi

# Grant Cloud Run access
print_step "Granting Cloud Run access to secrets..."

PROJECT_NUMBER=$(gcloud projects describe $PROJECT_ID --format='value(projectNumber)')
SERVICE_ACCOUNT="${PROJECT_NUMBER}-compute@developer.gserviceaccount.com"

for secret in supabase-url supabase-anon-key supabase-service-key secret-key; do
    gcloud secrets add-iam-policy-binding $secret \
        --member="serviceAccount:${SERVICE_ACCOUNT}" \
        --role="roles/secretmanager.secretAccessor" \
        --quiet 2>/dev/null || true
done

print_success "Secrets setup completed!"
echo ""
echo "Secrets yang dibuat:"
echo "  - supabase-url"
echo "  - supabase-anon-key"
echo "  - supabase-service-key"
echo "  - secret-key"

