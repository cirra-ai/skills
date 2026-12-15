# sf-provisioning dispatch tests

Each test case describes a user input and expected behavior.
Phase 1 (static) validates dispatch routing and tool references against SKILL.md.
Phase 2 (prompt) constructs the full prompt and validates its structure.

---

## provision contractor user

- **Input**: `/sf-provisioning create-user Jane Doe contractor`
- **Dispatch**: Provision User
- **Init required**: yes
- **Init timing**: before-workflow
- **Path**: full
- **First tool**: `cirra_ai_init`
- **Tool params**: `(no parameters)`
- **Should call**: `cirra_ai_init`, `soql_query`, `user_create`, `permission_set_assignments`, `link_build`
- **Should NOT call**: `metadata_create`, `metadata_delete`
- **Should ask user**: yes (must present full provisioning plan and get explicit approval before any write)
- **Follow-up skills**: `sf-permissions`, `sf-metadata`

**Notes**: Full Provision User workflow. Discovery phase must query active contractor users to read off the org's username pattern, profile, license, and assigned permission sets BEFORE proposing any values. Username must be checked for global uniqueness with `soql_query` on `User`. `user_create` should prefer `template=<comparable contractor>` over inventing properties (the `properties` map has been seen to fail with "No such column '0'"). Permission set assignments are added separately via `permission_set_assignments` because clones do not copy them. Verification `soql_query` follows. Final report includes a `link_build` to the user setup record.

---

## grant scratch org capability

- **Input**: `/sf-provisioning grant scratch-org access to jane@cirra.ai`
- **Dispatch**: Grant Capability
- **Init required**: yes
- **Init timing**: before-workflow
- **Path**: full
- **First tool**: `cirra_ai_init`
- **Tool params**: `(no parameters)`
- **Should call**: `cirra_ai_init`, `soql_query`, `permission_set_assignments`
- **Should NOT call**: `user_create`, `metadata_create`
- **Should ask user**: yes (must confirm "create only" vs "create + manage" scope and get plan approval)
- **Follow-up skills**: `sf-permissions`, `sf-metadata`

**Notes**: Capability search uses `soql_query` on `ObjectPermissions` filtered to `ScratchOrgInfo` / `ActiveScratchOrg` to find the existing permission set that already grants this (typically the standard `SFDX` permission set). MUST NOT create a new permission set when one exists. Scope clarification ("create" vs "create + manage") is mandatory — different access sets. After approval, `permission_set_assignments` operation `add` assigns the existing PS.

---

## mirror access from one user to another

- **Input**: `/sf-provisioning mirror access from john@cirra.ai to jane@cirra.ai`
- **Dispatch**: Mirror a User
- **Init required**: yes
- **Init timing**: before-workflow
- **Path**: full
- **First tool**: `cirra_ai_init`
- **Tool params**: `(no parameters)`
- **Should call**: `cirra_ai_init`, `user_describe`, `soql_query`, `user_create`, `permission_set_assignments`, `link_build`
- **Should NOT call**: `metadata_create`, `metadata_delete`
- **Should ask user**: yes (must confirm new user identity fields — firstName/lastName/username/email — and approve plan)
- **Follow-up skills**: `sf-permissions`

**Notes**: Mirror workflow reads the model user's record via `user_describe` (`ProfileId`, `UserRoleId`, locale) and its permission set assignments via `soql_query` on `PermissionSetAssignment`, because `user_describe` does not return them; `soql_query` is also used for the username-availability check. `user_create` uses `template=<model user>` to clone profile/locale. CRITICAL: clones do NOT copy permission set assignments — each PS the model user has must be re-assigned via `permission_set_assignments` (`add`).

---

## deactivate user for offboarding

- **Input**: `/sf-provisioning deactivate john@cirra.ai`
- **Dispatch**: Revoke / Deactivate
- **Init required**: yes
- **Init timing**: before-workflow
- **Path**: full
- **First tool**: `cirra_ai_init`
- **Tool params**: `(no parameters)`
- **Should call**: `cirra_ai_init`, `user_describe`, `soql_query`, `user_update`
- **Should NOT call**: `user_create`, `metadata_delete`, `sobject_dml`
- **Should ask user**: yes (must surface dependency check results and confirm deactivation)
- **Follow-up skills**: `sf-permissions`, `sf-audit`

**Notes**: Dependency-check phase queries record ownership and running automation owned by the user with `soql_query` and surfaces results BEFORE deactivation. Deactivation uses `user_update` with `operation="deactivate"`. Users cannot be deleted in Salesforce — only deactivated or frozen. For freeze instead, the skill uses `user_update` with `operation="freeze"` (`UserLogin` is only queried to verify `IsFrozen`).

---

## revoke a single permission set

- **Input**: `/sf-provisioning revoke SFDX from jane@cirra.ai`
- **Dispatch**: Revoke / Deactivate
- **Init required**: yes
- **Init timing**: before-workflow
- **Path**: fast
- **First tool**: `cirra_ai_init`
- **Tool params**: `(no parameters)`
- **Should call**: `cirra_ai_init`, `soql_query`, `permission_set_assignments`
- **Should NOT call**: `user_update`, `metadata_delete`
- **Should ask user**: yes (must confirm narrow revoke vs full deactivation and approve plan)
- **Follow-up skills**: `sf-permissions`

**Notes**: Narrow revoke path — `permission_set_assignments` with operation `remove`. The skill must distinguish a narrow PS revoke from a full user deactivation. `soql_query` first to confirm the assignment exists, then remove, then verify.

---

## unclear request — must ask archetype

- **Input**: `/sf-provisioning create-user Alex Kim`
- **Dispatch**: Provision User
- **Init required**: yes
- **Init timing**: before-workflow
- **Path**: full
- **First tool**: `cirra_ai_init`
- **Tool params**: `(no parameters)`
- **Should call**: `cirra_ai_init`
- **Should NOT call**: `user_create`, `permission_set_assignments`, `metadata_create`
- **Should ask user**: yes (must ask the archetype — internal admin, contractor, or integration user — before discovery via `AskUserQuestion`)
- **Follow-up skills**: `sf-permissions`

**Notes**: Archetype is ambiguous. Per SKILL.md, the skill MUST call `AskUserQuestion` to clarify "Is this an internal admin, a contractor, or an integration user?" before running discovery queries. License/profile must not be guessed.

---

## missing field access — permission set, not a profile edit

- **Input**: `/sf-provisioning grant Account.Site field access for a Standard User`
- **Dispatch**: Grant Capability
- **Init required**: yes
- **Init timing**: before-workflow
- **Path**: full
- **First tool**: `cirra_ai_init`
- **Tool params**: `(no parameters)`
- **Should call**: `cirra_ai_init`, `soql_query`, `permission_set_assignments`
- **Should NOT call**: `profile_update`, `profile_clone`, `user_create`
- **Should ask user**: yes (present the permission-set plan and get approval before any write)
- **Follow-up skills**: `sf-permissions`, `sf-metadata`

**Notes**: Routes to Grant Capability. The user cannot see `Account.Site` and the Standard User profile has no `FieldPermissions` row for it. The plan MUST recommend an existing permission set (`IsOwnedByProfile = false`) that already grants `Account.Site`, or a new minimal permission set created with `metadata_create` / `permission_set_update`. Reuse only after `soql_query` shows the candidate does not grant materially more than `Account.Site` and the user's license can accept it (`PermissionSet.LicenseId`). Both branches assign with `permission_set_assignments` after approval. MUST NOT recommend editing the Standard User profile, and MUST NOT call `profile_update`, unless the user explicitly says they prefer a profile change. Also mention checking the Account page layout as a separate step. A profile that lacks the field explains the symptom; it is not the fix.

---

## why someone cannot see a field

- **Input**: `Why can't Jane see Account.Site?`
- **Dispatch**: Explain Access
- **Init required**: yes
- **Init timing**: before-workflow
- **Path**: full
- **First tool**: `cirra_ai_init`
- **Tool params**: `(no parameters)`
- **Should call**: `cirra_ai_init`, `soql_query`, `tooling_api_query`, `profile_describe`, `metadata_read`
- **Should NOT call**: `permission_set_assignments`, `profile_update`, `metadata_update`, `user_create`
- **Should ask user**: no (nothing is changed; say what each source grants and name a cause only when the checks show one)
- **Follow-up skills**: `sf-permissions`

**Notes**: Routes to Explain Access because no change was asked for. Find the person by `Username`, not `Email`, and take `Profile.Name` from that `soql_query`. `user_describe` does not return the profile name or permission set assignments; it does return `IsFrozen`. When `IsActive` is false or `IsFrozen` is true, that is the cause: stop, and do not name a permission or a layout. For the field, `tooling_api_query` on `EntityParticle` reads `IsPermissionable` before any `FieldPermissions` query. Field read also comes from the object's `PermissionsViewAllFields`, which grants read on every field and does not grant edit. Check that same permission on the profile's permission set (an `ObjectPermissions` query for create or delete) and on assigned permission sets. For an assigned permission set, reuse the matching step 4 query but drop `IsOwnedByProfile = true` and `Profile.Name`, or the query returns no rows. Count an assignment only when `IsActive` is true, and treat an assignment with `PermissionSetGroupId` as a group rather than a direct permission set. Permission sets that would grant field read include those with `PermissionsViewAllFields`, not only `FieldPermissions` rows. For a permission set group, read the permission set with `Type = 'Group'` and treat it as current only when `PermissionSetGroup.Status` is `Updated`. The page layout comes from `profile_describe` `layoutAssignments` for the object. Match `recordType` as `Object.RecordTypeName`, and the entry with no `recordType` is the default. Then `metadata_read` of that layout. Do not assign or edit anything. When they later ask for the access, continue with Grant Capability.
