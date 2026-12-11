#!/usr/bin/env bash

# This script creates a cross-account Route53 Private Hosted Zone association
# between the central foundations-shared account and a remote spoke account's VPC.

set -e

HOSTED_ZONE_ID="${HOSTED_ZONE_ID: }"
REGION="eu-west-2"
SHARED_PROFILE="foundations-shared"

if [ "$#" -ne 2 ]; then
    echo "Usage: $0 <spoke-vpc-id> <spoke-aws-profile>"
    echo "Example: $0 vpc-0abcd1234efgh5678 foundations-preprod"
    echo ""
    echo "Available Spoke Profiles:"
    echo "  - foundations-shared"
    echo "  - foundations-prod"
    echo "  - foundations-prod-teach"
    echo "  - foundations-prod-careo"
    echo "  - foundations-management"
    echo "  - foundations-archive"
    echo "  - foundations-audit"
    exit 1
fi

VPC_ID=$1
SPOKE_PROFILE=$2

echo "Step 1: Authorizing the association from the account..."
aws route53 create-vpc-association-authorization \
    --hosted-zone-id "$HOSTED_ZONE_ID" \
    --vpc VPCRegion="$REGION",VPCId="$VPC_ID" \
    --profile "$SHARED_PROFILE" \
    --region "$REGION" || true  # Ignore errors if authorization already exists

echo "Step 2: Associating the VPC from the spoke account ($SPOKE_PROFILE)..."
aws route53 associate-vpc-with-hosted-zone \
    --hosted-zone-id "$HOSTED_ZONE_ID" \
    --vpc VPCRegion="$REGION",VPCId="$VPC_ID" \
    --profile "$SPOKE_PROFILE" \
    --region "$REGION"

echo "Association successful! The spoke VPC $VPC_ID can now resolve the shared private hosted zone."
