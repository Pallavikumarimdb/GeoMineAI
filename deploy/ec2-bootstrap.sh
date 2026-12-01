#!/usr/bin/env bash
# One-time setup script for a fresh Ubuntu 22.04/24.04 EC2 instance.
# Usage: curl -fsSL <raw-url> | bash   OR   bash deploy/ec2-bootstrap.sh
set -euo pipefail

sudo apt-get update
sudo apt-get install -y ca-certificates curl gnupg unzip

# Install Docker Engine + Compose plugin
if ! command -v docker >/dev/null 2>&1; then
  curl -fsSL https://get.docker.com | sudo sh
  sudo usermod -aG docker "$USER"
fi

# Install AWS CLI v2 (for ECR login and S3 artifact sync)
if ! command -v aws >/dev/null 2>&1; then
  ARCH="$(uname -m)"
  curl -fsSL "https://awscli.amazonaws.com/awscli-exe-linux-${ARCH}.zip" -o /tmp/awscliv2.zip
  unzip -q /tmp/awscliv2.zip -d /tmp
  sudo /tmp/aws/install
  rm -rf /tmp/aws /tmp/awscliv2.zip
fi

sudo mkdir -p /opt/geomine/artifacts /opt/geomine/config /opt/geomine/deploy
sudo chown -R "$USER":"$USER" /opt/geomine

cat <<'EOF'

EC2 bootstrap complete.

Next steps:
  1. Log out and back in (or run `newgrp docker`) so docker group membership applies.
  2. Attach an IAM Role to this EC2 instance with:
       - AmazonEC2ContainerRegistryReadOnly
       - Read-only access to your S3 artifacts bucket (s3:GetObject, s3:ListBucket)
  3. Create /opt/geomine/.env with your runtime variables (LLM_*, DOMAIN, CORS_ORIGINS).
  4. Upload pipeline artifacts once from your workstation:
       aws s3 sync artifacts/ s3://<your-artifacts-bucket>/
  5. Push to main (or trigger "Deploy to AWS EC2" in GitHub Actions).
EOF
