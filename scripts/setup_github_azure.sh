#!/usr/bin/env bash
# Run once in Azure Cloud Shell Bash. Creates a deployment identity, not a new hosting plan.
set -euo pipefail

deploy_group='lecture-notes-rg'
deploy_app='lecture-notes-assistant-ll'
deploy_identity='lecture-notes-github-ll'
deploy_repo='lukelesinski/lecture-notes-assistant'

deploy_app_id=$(az webapp show --resource-group "$deploy_group" --name "$deploy_app" --query id --output tsv)
deploy_location='westus'
deploy_subscription=$(az account show --query id --output tsv)
deploy_tenant=$(az account show --query tenantId --output tsv)

if ! az identity show --resource-group "$deploy_group" --name "$deploy_identity" --output none 2>/dev/null; then
  az identity create --resource-group "$deploy_group" --name "$deploy_identity" --location "$deploy_location" --output none
fi
deploy_principal=$(az identity show --resource-group "$deploy_group" --name "$deploy_identity" --query principalId --output tsv)
deploy_client=$(az identity show --resource-group "$deploy_group" --name "$deploy_identity" --query clientId --output tsv)

deploy_role_count=$(az role assignment list --scope "$deploy_app_id" --query "[?principalId=='$deploy_principal' && roleDefinitionName=='Website Contributor'] | length(@)" --output tsv)
if [ "$deploy_role_count" = '0' ]; then
  az role assignment create --assignee-object-id "$deploy_principal" --assignee-principal-type ServicePrincipal --role 'Website Contributor' --scope "$deploy_app_id" --output none
fi

az identity federated-credential create \
  --resource-group "$deploy_group" --identity-name "$deploy_identity" --name github-main \
  --issuer 'https://token.actions.githubusercontent.com' \
  --subject 'repo:lukelesinski@143552125/lecture-notes-assistant@1461657455:ref:refs/heads/main' \
  --audiences 'api://AzureADTokenExchange' --output none

printf '\nAzure deployment identity configured for %s on main.\n' "$deploy_repo"
printf 'Add these three GitHub Actions repository VARIABLES (these IDs are not keys):\n\n'
printf 'AZURE_CLIENT_ID=%s\nAZURE_TENANT_ID=%s\nAZURE_SUBSCRIPTION_ID=%s\n' "$deploy_client" "$deploy_tenant" "$deploy_subscription"
printf '\nRole: Website Contributor, scoped only to %s.\n' "$deploy_app"
printf 'Keep Speech/Language keys and the telemetry connection string in App Service settings.\n'
