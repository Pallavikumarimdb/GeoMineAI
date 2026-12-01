# Deploying GeoMineAI to AWS EC2 (S3 + ECR + GitHub Actions)

This deployment uses:
- **Amazon ECR** for the single-container `app` image (`Dockerfile`, target `app`).
- **Amazon S3** for pipeline artifacts (`artifacts/`), synced to `/opt/geomine/artifacts` on EC2 during deploy.
- **Amazon EC2** (`t3.small` or `t3.medium` Ubuntu 22.04/24.04, 20 GB EBS) running Docker Compose (`docker-compose.prod.yml`) + **Caddy** for automatic HTTPS.
- **GitHub Actions** (`.github/workflows/deploy-aws-ec2.yml`) for CI verification, ECR push, S3 artifact sync, and zero-fuss EC2 deployment.

---

## 1. One-Time AWS Setup

1. **Create an S3 bucket** for artifacts (e.g. `geomine-artifacts-prod`) and upload your generated artifacts:
   ```bash
   aws s3 sync artifacts/ s3://geomine-artifacts-prod/
   ```
2. **Create an ECR repository** (e.g. `geomine-ai`) in your target region (e.g. `ap-south-1` or `us-east-1`).
3. **Launch an EC2 instance** (Ubuntu 22.04/24.04, `t3.small` or `t3.medium`):
   - **Security Group**: Allow inbound `22` (SSH, restrict to your IP or GitHub Actions), `80` (HTTP), and `443` (HTTPS).
   - **IAM Instance Profile**: Attach a role with `AmazonEC2ContainerRegistryReadOnly` and read access (`s3:GetObject`, `s3:ListBucket`) to your S3 artifacts bucket.
4. **Bootstrap the EC2 instance**:
   ```bash
   ssh ubuntu@<EC2_PUBLIC_IP>
   # Copy or run deploy/ec2-bootstrap.sh
   bash ec2-bootstrap.sh
   ```
5. **Create `/opt/geomine/.env` on EC2** (copy from `.env.example` and add your domain/LLM keys):
   ```env
   DOMAIN=:80
   # Set DOMAIN=geomine.yourdomain.com once DNS points to the EC2 IP for automatic Let's Encrypt HTTPS
   CORS_ORIGINS=["*"]
   LLM_BASE_URL=
   LLM_API_KEY=
   LLM_MODEL=
   ```

---

## 2. GitHub Repository Secrets & Variables

Add these in **GitHub → Settings → Secrets and variables → Actions**:

| Name | Kind | Example / Description |
|---|---|---|
| `AWS_ACCESS_KEY_ID` | Secret | IAM user key with ECR push permission |
| `AWS_SECRET_ACCESS_KEY` | Secret | IAM user secret key |
| `AWS_REGION` | Variable / Secret | e.g. `us-east-1` |
| `ECR_REPOSITORY` | Secret / Variable | `geomine-ai` |
| `ARTIFACTS_S3_BUCKET` | Secret / Variable | `geomine-artifacts-prod` |
| `EC2_HOST` | Secret | Public IP or DNS of your EC2 instance |
| `EC2_USER` | Secret | `ubuntu` |
| `EC2_SSH_KEY` | Secret | Private `.pem` key contents for SSH |

---

## 3. Deploying

- Every push to `main` (or manual **Run workflow** on `Deploy to AWS EC2`) runs:
  1. **Verify**: Python `ruff` + `pytest`, Web `eslint` + `tsc` + `vitest` + `vite build`.
  2. **Build & Push**: Builds `Dockerfile` (`target: app`) and pushes `:<sha>` and `:latest` to Amazon ECR.
  3. **Deploy**: Syncs `docker-compose.prod.yml`, `config/`, and `deploy/Caddyfile` to `/opt/geomine/`, runs `aws s3 sync s3://$ARTIFACTS_S3_BUCKET /opt/geomine/artifacts --delete` on EC2, pulls the new image, restarts `docker compose -f docker-compose.prod.yml up -d`, and verifies `http://127.0.0.1:8000/health`.
