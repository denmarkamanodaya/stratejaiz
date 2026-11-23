#!/usr/bin/env bash
# Removes every AWS resource of the judges' demo (D-42: torn down after the hackathon).
# Usage: STRATEJAIZ_AWS_PROFILE=<profile> scripts/teardown-aws.sh
set -euo pipefail

PROFILE="${STRATEJAIZ_AWS_PROFILE:?set STRATEJAIZ_AWS_PROFILE}"
REGION="${STRATEJAIZ_AWS_REGION:-us-west-2}"
NAME="stratejaiz-demo"
ROLE="stratejaiz-demo-lambda"
aws_() { aws --profile "$PROFILE" --region "$REGION" "$@"; }

aws_ lambda delete-function-url-config --function-name "$NAME" 2>/dev/null || true
aws_ lambda delete-function --function-name "$NAME" 2>/dev/null || true
aws_ ecr delete-repository --repository-name "$NAME" --force >/dev/null 2>/dev/null || true
aws_ iam detach-role-policy --role-name "$ROLE" \
  --policy-arn arn:aws:iam::aws:policy/service-role/AWSLambdaBasicExecutionRole 2>/dev/null || true
aws_ iam delete-role --role-name "$ROLE" 2>/dev/null || true
echo "teardown: removed function, URL, image repository and role (if they existed)"
