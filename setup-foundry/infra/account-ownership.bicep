param accountName string

resource account 'Microsoft.CognitiveServices/accounts@2025-06-01' existing = {
  name: accountName
}

output owner string = account.?tags[?'workshop-setup-owner'] ?? ''
