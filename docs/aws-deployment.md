# AWS Production Deployment & Bedrock Extension Guide

This appendix describes how to deploy **`ChainCopilot` V2.1** on AWS and optionally swap in **Amazon Bedrock** behind the single `LLMProvider` interface in `src/agent/providers.py`.

> **Runtime Note**: The V2.1 runtime keeps zero unused cloud SDK dead code in `src/agent/providers.py` (shipping only `OpenAIProvider` + `DeterministicOfflineProvider`). Implementing a `BedrockProvider` class against the existing `LLMProvider` protocol is a clean drop-in extension when deploying inside an AWS account.

## Target Reference Architecture

```mermaid
flowchart LR
    User["Ops Users (Browser)"] --> CF["Amazon CloudFront + S3\n(React 2-Page SPA Build)"]
    User --> ALB["Application Load Balancer"]
    ALB --> ECS["ECS Fargate / App Runner\n(FastAPI Backend Container)"]

    ECS --> LLM["OpenAI API or Optional Bedrock\n(bedrock-runtime Converse API)"]
    ECS --> KB["Optional: Bedrock Managed KB\n(S3 SOP Corpus)"]
    ECS --> S3M["Amazon S3\n(Calibrated Model Bundle)"]
    ECS --> RDS["Amazon RDS PostgreSQL\n(Order & Tier Capacity State)"]

    ECS --> CW["CloudWatch Logs & Metrics"]
    ECS --> SM["AWS Secrets Manager"]
    SM --> ECS
```

## Service Mapping

| Local Component | AWS Production Equivalent |
| :--- | :--- |
| React 2-page build (`frontend/dist`) | Amazon S3 + CloudFront (OAC) |
| FastAPI container (`Dockerfile.backend`) | AWS App Runner or ECS Fargate |
| `src/agent/providers.py` (`LLMProvider`) | External OpenAI via Secrets Manager **or** custom `BedrockProvider` (`bedrock-runtime` Converse API) |
| `artifacts/chroma_db` (named volume) | Amazon Bedrock Managed Knowledge Base or OpenSearch Serverless |
| `data/chain_copilot.db` (named volume) | Amazon RDS PostgreSQL |
| `artifacts/xgb_calibrated_bundle.joblib` | Versioned S3 bucket (optional SageMaker AI real-time endpoint) |
| Structured traces & latency | Amazon CloudWatch Logs + AWS CloudTrail |

## Optional `BedrockProvider` Implementation Checklist

1. Implement `BedrockProvider` satisfying `LLMProvider.synthesize(...)` in `src/agent/providers.py`.
2. Use the `bedrock-runtime` client (not `bedrock`) with adaptive retries:
   ```python
   boto3.client(
       "bedrock-runtime",
       region_name=region,
       config=Config(retries={"max_attempts": 5, "mode": "adaptive"}, read_timeout=20),
   )
   ```
3. Always set `inferenceConfig={"maxTokens": 1100, "temperature": 0.2}` explicitly.
4. For cross-region inference profiles, grant IAM permissions to **both** the `inference-profile` ARN and the wildcard-region `foundation-model` ARN (never `bedrock:*` or `AmazonBedrockFullAccess`).
5. Keep `src/agent/copilot.py`'s deterministic-first pipeline unchanged so Bedrock timeouts cleanly fall back to `DeterministicOfflineProvider`.

## Container Deployment Steps (ECR + App Runner)

```bash
AWS_REGION=ap-southeast-1
ACCOUNT_ID=$(aws sts get-caller-identity --query Account --output text)
ECR_URI="${ACCOUNT_ID}.dkr.ecr.${AWS_REGION}.amazonaws.com/chain-copilot-api"

aws ecr create-repository --repository-name chain-copilot-api --region "$AWS_REGION"
aws ecr get-login-password --region "$AWS_REGION" | docker login --username AWS --password-stdin "$ECR_URI"
docker build -f Dockerfile.backend -t chain-copilot-api .
docker tag chain-copilot-api:latest "${ECR_URI}:latest"
docker push "${ECR_URI}:latest"
```

## MLOps & Evaluation Gates

- Re-run `src.data.prepare_dataco --strict-real` and `src.ml.train` on fresh order batches via EventBridge + ECS Scheduled Tasks / SageMaker Pipelines.
- Monitor rolling `Brier Score`, `ECE`, and feature drift on `Shipping Mode` / `Order Region` / `Sales` distributions.
- Gate CI/CD releases on `pytest -v` and `eval/eval_rag.py` regression checks (keeping `EN_paraphrased`, `ZH_crosslingual`, `Multi_SOP`, and `Abstention` subsets monitored separately).
