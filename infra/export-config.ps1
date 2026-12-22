$rg        = "minishop-rg"
$catalog   = "catalog2"
$frontend  = "minishop-frontend"
$function  = "minishop-order-service"
$cosmos    = "minishop-cosmos"   # your actual Cosmos account name
$acr       = "minishopacrtert"
$kv        = "minishop-kv"
$out       = "infra\exported"
New-Item -ItemType Directory -Force $out | Out-Null

# Keep only non-sensitive values; everything else is redacted
$safe = 'WEBSITES_PORT','CATALOG_URL','ORDER_URL','FUNCTIONS_WORKER_RUNTIME'
function Save-Settings($json, $file) {
    $json | ConvertFrom-Json | ForEach-Object {
        $v = if ($_.value -like '@Microsoft.KeyVault*' -or $_.name -in $safe) { $_.value } else { '<redacted>' }
        [pscustomobject]@{ name = $_.name; value = $v }
    } | ConvertTo-Json | Set-Content -Encoding utf8 $file
}

# Inventory
az resource list -g $rg -o json                                   | Set-Content "$out\resources.json"

# Web apps and function app
az webapp show -g $rg -n $catalog  -o json                        | Set-Content "$out\webapp-catalog.json"
az webapp show -g $rg -n $frontend -o json                        | Set-Content "$out\webapp-frontend.json"
az functionapp show -g $rg -n $function -o json                   | Set-Content "$out\functionapp-orders.json"
Save-Settings (az webapp config appsettings list -g $rg -n $catalog -o json)       "$out\appsettings-catalog.json"
Save-Settings (az webapp config appsettings list -g $rg -n $frontend -o json)      "$out\appsettings-frontend.json"
Save-Settings (az functionapp config appsettings list -g $rg -n $function -o json) "$out\appsettings-function.json"
az appservice plan list -g $rg -o json                            | Set-Content "$out\app-service-plan.json"

# Cosmos DB: database and containers (partition keys)
az cosmosdb sql database list -g $rg -a $cosmos -o json          | Set-Content "$out\cosmos-databases.json"
az cosmosdb sql container list -g $rg -a $cosmos -d minishop -o json | Set-Content "$out\cosmos-containers.json"

# Registry, vault (secret NAMES only, never values) and identity/access
az acr repository list -n $acr -o json                            | Set-Content "$out\acr-repositories.json"
az keyvault secret list --vault-name $kv --query "[].{name:name, enabled:attributes.enabled}" -o json | Set-Content "$out\keyvault-secret-names.json"
az role assignment list --all --resource-group $rg -o json       | Set-Content "$out\role-assignments.json"

Write-Host "Export done in $out"