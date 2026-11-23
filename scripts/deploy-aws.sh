#!/usr/bin/env bash
# Deploys the judges' demo to AWS Lambda (container image + Function URL), D-42/D-48/D-87.
# Owner-run only: every run needs an explicit owner yes. Builds on this machine; the image holds
# gold tables, models and static tables only (`stratejaiz package` refuses anything else).
#
# Usage: STRATEJAIZ_AWS_PROFILE=<profile> scripts/deploy-aws.sh
# Needs: Docker running, .env with DEMO_PASSWORD_HASH (single-quoted) and SESSION_SECRET.
set -euo pipefail

PROFILE="${STRATEJAIZ_AWS_PROFILE:?set STRATEJAIZ_AWS_PROFILE to the dedicated AWS profile}"
REGION="${STRATEJAIZ_AWS_REGION:-us-west-2}"
NAME="stratejaiz-demo"
ROLE="stratejaiz-demo-lambda"
TAGS="Key=project,Value=stratejaiz"
aws_() { aws --profile "$PROFILE" --region "$REGION" "$@"; }

root=$(git rev-parse --show-toplevel)
cd "$root"
ACCOUNT=$(aws_ sts get-caller-identity --query Account --output text)
REGISTRY="$ACCOUNT.dkr.ecr.$REGION.amazonaws.com"
TAG=$(git rev-parse --short HEAD)
IMAGE="$REGISTRY/$NAME:$TAG"
echo "deploy: account $ACCOUNT, region $REGION, image tag $TAG"

uv run stratejaiz package

aws_ ecr describe-repositories --repository-names "$NAME" >/dev/null 2>&1 || \
  aws_ ecr create-repository --repository-name "$NAME" --image-scanning-configuration scanOnPush=true \
    --tags "$TAGS" >/dev/null
aws_ ecr get-login-password | docker login --username AWS --password-stdin "$REGISTRY"
# Lambda needs a Docker v2 manifest, so no provenance attestation (an OCI index).
docker buildx build --platform linux/arm64 --provenance=false -t "$IMAGE" --push var/deploy/bundle

if ! aws_ iam get-role --role-name "$ROLE" >/dev/null 2>&1; then
  aws_ iam create-role --role-name "$ROLE" --tags "$TAGS" --assume-role-policy-document \
    '{"Version":"2012-10-17","Statement":[{"Effect":"Allow","Principal":{"Service":"lambda.amazonaws.com"},"Action":"sts:AssumeRole"}]}' >/dev/null
  aws_ iam attach-role-policy --role-name "$ROLE" \
    --policy-arn arn:aws:iam::aws:policy/service-role/AWSLambdaBasicExecutionRole
  sleep 10  # IAM propagation before Lambda can assume the new role
fi
ROLE_ARN=$(aws_ iam get-role --role-name "$ROLE" --query Role.Arn --output text)

# Secrets go from .env to a 600 temp file, never onto the command line or into the repo.
envfile=$(mktemp)
chmod 600 "$envfile"
trap 'rm -f "$envfile"' EXIT
uv run python - "$envfile" <<'PY'
import json, sys
from pathlib import Path
values = {}
for line in Path(".env").read_text().splitlines():
    if "=" in line and not line.lstrip().startswith("#"):
        key, _, value = line.partition("=")
        values[key.strip()] = value.strip().strip("'\"")
missing = [k for k in ("DEMO_PASSWORD_HASH", "SESSION_SECRET") if not values.get(k)]
if missing:
    sys.exit(f"deploy: .env is missing {', '.join(missing)}")
env = {"DEMO_AUTH": "on", "DEMO_PASSWORD_HASH": values["DEMO_PASSWORD_HASH"],
       "SESSION_SECRET": values["SESSION_SECRET"], "STRATEJAIZ_MODE": "local", "OMP_NUM_THREADS": "1"}
Path(sys.argv[1]).write_text(json.dumps({"Variables": env}))
PY

if aws_ lambda get-function --function-name "$NAME" >/dev/null 2>&1; then
  aws_ lambda update-function-code --function-name "$NAME" --image-uri "$IMAGE" >/dev/null
  aws_ lambda wait function-updated-v2 --function-name "$NAME"
  aws_ lambda update-function-configuration --function-name "$NAME" --environment "file://$envfile" >/dev/null
else
  aws_ lambda create-function --function-name "$NAME" --package-type Image --code "ImageUri=$IMAGE" \
    --role "$ROLE_ARN" --architectures arm64 --memory-size 2048 --timeout 30 \
    --environment "file://$envfile" --tags project=stratejaiz >/dev/null
fi
aws_ lambda wait function-updated-v2 --function-name "$NAME"

# The app's password gate protects the site; the URL itself is public (auth type NONE).
if ! aws_ lambda get-function-url-config --function-name "$NAME" >/dev/null 2>&1; then
  aws_ lambda create-function-url-config --function-name "$NAME" --auth-type NONE >/dev/null
  aws_ lambda add-permission --function-name "$NAME" --statement-id url-invoke-url \
    --action lambda:InvokeFunctionUrl --principal "*" --function-url-auth-type NONE >/dev/null
  aws_ lambda add-permission --function-name "$NAME" --statement-id url-invoke-function \
    --action lambda:InvokeFunction --principal "*" --invoked-via-function-url >/dev/null
fi
URL=$(aws_ lambda get-function-url-config --function-name "$NAME" --query FunctionUrl --output text)
echo "deploy: live at $URL (password-protected)"
