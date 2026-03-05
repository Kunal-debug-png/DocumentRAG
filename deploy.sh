#!/bin/bash

# Exit on any error
set -e

PROJECT_ID="sylvan-terra-478220-g2"
REGION="us-central1"
SERVICE_NAME="lease-ai-parser"

echo "Authenticating gcloud with the local service account key..."
gcloud auth activate-service-account --key-file=sylvan-terra-478220-g2-e320a065e94b.json

echo "Setting Google Cloud Project..."
gcloud config set project $PROJECT_ID

echo "Deploying the AI app to Google Cloud Run from source..."

gcloud run deploy $SERVICE_NAME \
  --source . \
  --region $REGION \
  --allow-unauthenticated \
  --port 8080 \
  --memory 2Gi \
  --service-account brck-login@sylvan-terra-478220-g2.iam.gserviceaccount.com

echo "Deployment finished gracefully! You can view the live app link in the gcloud output above."
