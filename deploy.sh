#!/bin/bash
# ============================================
# Script Deploy JKS Engine ke Google Cloud Run
# ============================================

set -e  # Exit on error

# Colors for output
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
NC='\033[0m' # No Color

# Configuration
PROJECT_ID="${GCP_PROJECT_ID:-}"
REGION="${GCP_REGION:-asia-southeast2}"  # Jakarta
REPO_NAME="${GCP_REPO_NAME:-jks-engine}"
SERVICE_NAME="${GCP_SERVICE_NAME:-jks-engine-api}"
IMAGE_NAME="${REGION}-docker.pkg.dev/${PROJECT_ID}/${REPO_NAME}/${SERVICE_NAME}"

# Functions
print_step() {
    echo -e "\n${GREEN}▶ $1${NC}"
}

print_warning() {
    echo -e "${YELLOW}⚠ $1${NC}"
}

print_error() {
    echo -e "${RED}✗ $1${NC}"
}

print_success() {
    echo -e "${GREEN}✓ $1${NC}"
}

check_command() {
    if ! command -v $1 &> /dev/null; then
        print_error "$1 tidak ditemukan. Silakan install terlebih dahulu."
        exit 1
    fi
}

# Step 1: Check prerequisites
print_step "Step 1: Checking prerequisites..."
check_command "gcloud"
check_command "docker"
print_success "Prerequisites OK"

# Step 2: Set project
if [ -z "$PROJECT_ID" ]; then
    print_warning "GCP_PROJECT_ID tidak di-set"
    echo "Masukkan Project ID:"
    read PROJECT_ID
    export GCP_PROJECT_ID=$PROJECT_ID
fi

print_step "Step 2: Setting GCP project to $PROJECT_ID"
gcloud config set project $PROJECT_ID
print_success "Project set to $PROJECT_ID"

# Step 3: Enable APIs
print_step "Step 3: Enabling required APIs..."
gcloud services enable cloudbuild.googleapis.com
gcloud services enable run.googleapis.com
gcloud services enable artifactregistry.googleapis.com
gcloud services enable secretmanager.googleapis.com
print_success "APIs enabled"

# Step 4: Create Artifact Registry (if not exists)
print_step "Step 4: Checking Artifact Registry repository..."
if ! gcloud artifacts repositories describe $REPO_NAME --location=$REGION &> /dev/null; then
    print_warning "Repository tidak ada, membuat baru..."
    gcloud artifacts repositories create $REPO_NAME \
        --repository-format=docker \
        --location=$REGION \
        --description="JKS Engine Docker images"
    print_success "Repository created"
else
    print_success "Repository sudah ada"
fi

# Step 5: Authenticate Docker
print_step "Step 5: Authenticating Docker..."
gcloud auth configure-docker ${REGION}-docker.pkg.dev --quiet
print_success "Docker authenticated"

# Step 6: Build Docker image
print_step "Step 6: Building Docker image..."
docker build -t ${IMAGE_NAME}:latest -t ${IMAGE_NAME}:$(git rev-parse --short HEAD 2>/dev/null || echo "latest") .
print_success "Image built"

# Step 7: Push image
print_step "Step 7: Pushing image to Artifact Registry..."
docker push ${IMAGE_NAME}:latest
print_success "Image pushed"

# Step 8: Deploy to Cloud Run
print_step "Step 8: Deploying to Cloud Run..."
print_warning "Pastikan sudah jalankan: ./setup-secrets.sh (secrets di Secret Manager)"

# Env vars (ALLOWED_ORIGINS: set manual atau export ALLOWED_ORIGINS sebelum deploy)
ENV_VARS="ENVIRONMENT=production,LOG_LEVEL=INFO"
if [ -n "$ALLOWED_ORIGINS" ]; then
    ENV_VARS="${ENV_VARS},ALLOWED_ORIGINS=${ALLOWED_ORIGINS}"
else
    print_warning "ALLOWED_ORIGINS tidak di-set. Setelah deploy, update via Console atau: gcloud run services update $SERVICE_NAME --region=$REGION --set-env-vars ALLOWED_ORIGINS=https://[url-service].run.app"
fi

gcloud run deploy $SERVICE_NAME \
    --image ${IMAGE_NAME}:latest \
    --region $REGION \
    --platform managed \
    --allow-unauthenticated \
    --port 8080 \
    --memory 2Gi \
    --cpu 2 \
    --min-instances 0 \
    --max-instances 10 \
    --timeout 300 \
    --concurrency 80 \
    --set-env-vars "$ENV_VARS" \
    --set-secrets "SUPABASE_URL=supabase-url:latest,SUPABASE_ANON_KEY=supabase-anon-key:latest,SUPABASE_SERVICE_ROLE_KEY=supabase-service-key:latest,SECRET_KEY=secret-key:latest" \
    --quiet

print_success "Deployment completed!"

# Step 9: Get service URL
print_step "Step 9: Getting service URL..."
SERVICE_URL=$(gcloud run services describe $SERVICE_NAME --region=$REGION --format='value(status.url)')
print_success "Service URL: $SERVICE_URL"

# Step 10: Test health check
print_step "Step 10: Testing health check..."
sleep 5
if curl -f -s "${SERVICE_URL}/api/health" > /dev/null; then
    print_success "Health check passed!"
    echo "Service is running at: $SERVICE_URL"
else
    print_warning "Health check failed. Check logs:"
    echo "gcloud run services logs read $SERVICE_NAME --region=$REGION"
fi

echo -e "\n${GREEN}========================================${NC}"
echo -e "${GREEN}Deployment selesai!${NC}"
echo -e "${GREEN}Service URL: $SERVICE_URL${NC}"
echo -e "${GREEN}========================================${NC}"

