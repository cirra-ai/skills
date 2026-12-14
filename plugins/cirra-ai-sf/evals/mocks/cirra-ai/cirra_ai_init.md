{
  "success": true,
  "message": "Operation completed successfully",
  "account": {
    "userName": "pat.admin@acme.example",
    "team": "Acme",
    "role": "Admin",
    "personalAccount": false,
    "teamOnly": false,
    "dashboard": "https://app.cirra.ai",
    "subscription": {
      "status": "active",
      "start": "2026-06-01T00:00:00.000Z",
      "periodEnd": "2027-06-01T00:00:00.000Z",
      "cancelAtPeriodEnd": false,
      "explanation": "Your subscription is set to auto-renew on Tue Jun 01 2027",
      "creditsRemaining": 1000,
      "creditsGranted": 1000,
      "creditsExplanation": "You have 1000 remaining (out of 1000)"
    }
  },
  "teams": {
    "current": "org_AcmeEval0001",
    "available": [
      {
        "id": "__Personal__",
        "name": "Personal Account"
      },
      {
        "id": "org_AcmeEval0001",
        "name": "Acme",
        "children": []
      }
    ]
  },
  "salesforceConnections": {
    "current": {
      "username": "cirra.integration@acme.example.uat",
      "userFullName": "Cirra Integration",
      "userId": "005Hs00000A1b2cIAB",
      "orgId": "00DHs0000012345MAA",
      "orgName": "Acme Corp",
      "orgType": "sandbox",
      "isSandbox": true,
      "instanceName": "CS42",
      "division": "N/A",
      "orgBaseUrl": "https://acme--uat.sandbox.my.salesforce.com",
      "orgLightningBaseUrl": "https://acme--uat.sandbox.lightning.force.com",
      "orgSetupBaseUrl": "https://acme--uat.sandbox.my.salesforce-setup.com",
      "status": "active"
    },
    "available": [
      {
        "username": "cirra.integration@acme.example.uat",
        "orgName": "Acme Corp",
        "orgType": "sandbox",
        "hostname": "acme--uat.sandbox.my.salesforce.com",
        "status": "active"
      }
    ]
  },
  "cirraContactInfo": {
    "email": "support@cirra.ai",
    "website": "https://cirra.ai/support",
    "docs": "https://docs.cirra.ai"
  },
  "context_handle": "ctx_eval_acme_uat_0001",
  "context_handle_instructions": "Pass this exact context_handle value as the context_handle argument on every subsequent Cirra AI tool call in this conversation: it carries the team and Salesforce connection this call reported. If a later call reports the handle is invalid or expired, call cirra_ai_init again and switch to the new value it returns. A call that carries neither this handle nor 'cirra_ai_team' + 'sf_user' is refused when the user has more than one place to work (several Cirra AI teams, or a team and a personal account). This call does not change the team or connection. When the user names a team or connection, call sf_connection_manage with action 'switch' first, then call cirra_ai_init with the context_handle that switch returns so the widget shows that connection."
}
