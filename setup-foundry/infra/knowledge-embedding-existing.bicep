param accountName string
param embeddingDeploymentName string

resource account 'Microsoft.CognitiveServices/accounts@2025-06-01' existing = {
  name: accountName
}

resource embedding 'Microsoft.CognitiveServices/accounts/deployments@2025-06-01' existing = {
  parent: account
  name: embeddingDeploymentName
}

output deploymentName string = embedding.name
