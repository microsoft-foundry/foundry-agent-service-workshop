targetScope = 'subscription'

param resourceGroupName string

resource workshopGroup 'Microsoft.Resources/resourceGroups@2024-03-01' existing = {
  name: resourceGroupName
}

output owner string = workshopGroup.?tags[?'workshop-setup-owner'] ?? ''
