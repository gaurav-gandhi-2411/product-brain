# Delta R1 to R2

Counts come from `source_version`: a source is unchanged when its key and content hash match in both releases (see D7). Screenshots and observations are hashed after times, random ids and JSON spacing are removed.

| Kind | Unchanged | Changed | Added | Removed |
|---|---|---|---|---|
| doc sections | 52 | 40 | 158 | 5 |
| code symbols | 212 | 128 | 313 | 51 |
| tests | 35 | 7 | 53 | 5 |
| ui observations | 195 | 49 | 10 | 0 |
| screenshots | 11 | 66 | 0 | 0 |
| issues | 0 | 0 | 16 | 0 |
| pull requests | 0 | 2 | 38 | 0 |
| total | 505 | 292 | 588 | 61 |

Issues and PRs: added means found in the 2026-07-26 to 2026-09-19 window and not stored for R1. Removed is always 0 for them: the 145 issues and 103 PRs of R1 are outside the R2 window, not gone. Changed means the same number with a different state or text.

## doc sections

Top 15 changed (by differing lines, then size change):

- `doc:usage/index.mdx#usage` (40 lines)
- `doc:configuration/environment-variables.mdx#public-and-private-mode` (11 lines)
- `doc:api/0-28/memoservice/CreateMemo.mdx#create-memo` (11 lines)
- `doc:api/0-28/memoservice/CreateMemoShare.mdx#create-memo-share` (11 lines)
- `doc:api/0-28/memoservice/DeleteMemoShare.mdx#delete-memo-share` (11 lines)
- `doc:api/0-28/memoservice/GetMemo.mdx#get-memo` (11 lines)
- `doc:api/0-28/memoservice/ListMemoShares.mdx#list-memo-shares` (11 lines)
- `doc:api/0-28/memoservice/ListMemos.mdx#list-memos` (11 lines)
- `doc:api/0-28/memoservice/UpdateMemo.mdx#update-memo` (11 lines)
- `doc:usage/sharing.mdx#visibility-levels` (7 lines)
- `doc:getting-started.mdx#5-understand-visibility` (7 lines)
- `doc:admin/users-roles.mdx#users-roles` (7 lines)
- `doc:usage/tags.mdx#tag-basics` (6 lines)
- `doc:usage/sharing.mdx#share-links` (6 lines)
- `doc:usage/reactions-comments.mdx#comments` (6 lines)

Top 15 added (by size):

- `doc:docs/design/api-abuse-controls.md#policy-table` (3140 chars)
- `doc:docs/design/multi-spaces.md#participation-and-governance` (2946 chars)
- `doc:docs/design/multi-spaces.md#security-invariants` (2940 chars)
- `doc:docs/design/multi-spaces.md#persistence-and-migration` (2722 chars)
- `doc:docs/design/multi-spaces.md#read-access-and-distribution` (2612 chars)
- `doc:docs/design/multi-spaces.md#alternatives-considered` (2509 chars)
- `doc:docs/design/multi-spaces.md#api-shape` (2508 chars)
- `doc:docs/design/api-abuse-controls.md#alternatives-considered` (2348 chars)
- `doc:docs/design/api-abuse-controls.md#client-identity` (2106 chars)
- `doc:CHANGELOG.md#bug-fixes` (2024 chars)
- `doc:docs/design/multi-spaces.md#research` (1964 chars)
- `doc:docs/design/api-abuse-controls.md#research` (1909 chars)
- `doc:docs/design/api-abuse-controls.md#limiter` (1819 chars)
- `doc:docs/design/multi-spaces.md#lifecycle` (1631 chars)
- `doc:integrations/api-access.mdx#0-31-client-migration` (1612 chars)

Removed (5, first 5):

- `doc:api/0-28/memoservice/GetMemoByShare.mdx#get-memo-by-share`
- `doc:integrations/rss.mdx#explore-feed`
- `doc:integrations/rss.mdx#rss`
- `doc:integrations/rss.mdx#user-feed`
- `doc:usage/tags.mdx#related-workflows`

## code symbols

Top 15 changed (by differing lines, then size change):

- `code:server/router/api/v1/memo_service.go#APIV1Service.UpdateMemo` (191 lines)
- `code:web/src/pages/MemoDetail.tsx#MemoDetail` (136 lines)
- `code:server/router/api/v1/attachment_service.go#APIV1Service.CreateAttachment` (127 lines)
- `code:server/router/api/v1/memo_service.go#APIV1Service.CreateMemo` (87 lines)
- `code:server/router/api/v1/memo_service_comments.go#APIV1Service.CreateMemoComment` (84 lines)
- `code:server/router/fileserver/fileserver.go#FileServerService.checkAttachmentPermission` (77 lines)
- `code:cmd/memos/main.go#init` (77 lines)
- `code:server/router/api/v1/memo_service.go#APIV1Service.DeleteMemo` (76 lines)
- `code:server/router/api/v1/memo_service_comments.go#APIV1Service.ListMemoComments` (65 lines)
- `code:server/router/api/v1/memo_relation_service.go#APIV1Service.ListMemoRelations` (62 lines)
- `code:web/src/contexts/InstanceContext.tsx#InstanceProvider` (52 lines)
- `code:server/router/api/v1/user_service.go#APIV1Service.CreateUser` (51 lines)
- `code:store/db/sqlite/memo.go#DB.UpdateMemo` (48 lines)
- `code:store/db/sqlite/memo.go#DB.CreateMemo` (44 lines)
- `code:server/router/api/v1/reaction_service.go#APIV1Service.UpsertMemoReaction` (41 lines)

Top 15 added (by size):

- `code:store/db/sqlite/memo_attachment.go#DB.ApplyMemoMutation` (5771 chars)
- `code:server/router/api/v1/attachment_service.go#APIV1Service.prepareAttachment` (3003 chars)
- `code:store/memo.go#ValidateMemoWriteSnapshot` (2979 chars)
- `code:server/router/api/v1/attachment_service.go#APIV1Service.processAndSaveAttachment` (2786 chars)
- `code:core/access/memo.go#CheckMemoReadContext` (2707 chars)
- `code:cmd/memos/main.go#runServer` (2611 chars)
- `code:store/db/sqlite/space.go#DB.ListSpaces` (2507 chars)
- `code:server/router/api/v1/memo_attachment_service.go#APIV1Service.extractManagedAttachmentReferences` (2506 chars)
- `code:server/router/api/v1/space_service.go#APIV1Service.ListUserSpaceInvitations` (2468 chars)
- `code:server/router/api/v1/space_service.go#APIV1Service.UpdateSpaceMember` (2415 chars)
- `code:server/router/api/v1/filter_access.go#collectSpaceFilterNames` (2305 chars)
- `code:server/router/api/v1/space_service.go#APIV1Service.ListSpaceInvitations` (2285 chars)
- `code:server/router/api/v1/memo_attachment_service.go#APIV1Service.applyMemoMutation` (2271 chars)
- `code:store/db/sqlite/memo_access.go#sqliteMemoAccessPredicate` (2257 chars)
- `code:server/router/api/v1/space_service.go#APIV1Service.resolveSpaceInvitationResource` (2250 chars)

Removed (51, first 51):

- `code:cmd/memos/main.go#printGreetings`
- `code:cmd/memos/main.go#var_block_L32`
- `code:internal/profile/profile.go#Profile.AllowAnonymous`
- `code:server/router/api/v1/attachment_service.go#APIV1Service.validateAttachmentFilter`
- `code:server/router/api/v1/attachment_service.go#SupportedThumbnailMimeTypes`
- `code:server/router/api/v1/attachment_service.go#const_block_L23`
- `code:server/router/api/v1/authz.go#Authorizer.allowedOnPrivateInstance`
- `code:server/router/api/v1/instance_service.go#const_block_L18`
- `code:server/router/api/v1/memo_attachment_service.go#APIV1Service.setMemoAttachmentsInternal`
- `code:server/router/api/v1/memo_relation_service.go#APIV1Service.convertMemoRelationFromStore`
- `code:server/router/api/v1/memo_relation_service.go#APIV1Service.setMemoRelationsInternal`
- `code:server/router/api/v1/memo_service.go#APIV1Service.checkMemoReadAccess`
- `code:server/router/api/v1/memo_service.go#fetchHTMLMeta`
- `code:server/router/api/v1/memo_service.go#isSSESuppressed`
- `code:server/router/api/v1/memo_service.go#suppressSSEKey`

## tests

Top 7 changed (by differing lines, then size change):

- `test:server/router/fileserver/fileserver_test.go#TestHasThumbnailSensitiveMetadata` (12 lines)
- `test:server/router/fileserver/fileserver_test.go#TestServeUserAvatar_PrivateInstanceRequiresAuth` (11 lines)
- `test:server/router/fileserver/fileserver_test.go#TestServeAttachmentFile_RefreshCookieAuthenticatesOwner` (5 lines)
- `test:server/router/fileserver/fileserver_test.go#TestServeAttachmentFile_PrivateInstanceDeniesAnonymous` (2 lines)
- `test:server/router/api/v1/test/memo_share_service_test.go#TestGetSharedMemo_ReturnsNotFoundForArchivedMemo` (2 lines)
- `test:server/router/api/v1/authz_test.go#TestAuthorizerCheckAccess` (2 lines)
- `test:server/router/api/v1/test/memo_share_service_test.go#TestGetSharedMemo_IncludesReactions` (2 lines)

Top 15 added (by size):

- `test:server/router/api/v1/space_service_test.go#TestSpaceServiceMembershipVisibilityAndGovernance` (2676 chars)
- `test:server/router/api/v1/space_service_test.go#TestSpaceInvitationNotificationLifecycle` (2609 chars)
- `test:store/test/space_test.go#TestSpaceStoreInvitationLifecycle` (2226 chars)
- `test:server/router/api/v1/test/memo_service_test.go#TestUpdateMemoPlacementAndAudienceContract` (1998 chars)
- `test:server/router/api/v1/test/memo_service_test.go#TestInstanceAdminIsSuperuserForNamedMemoOperations` (1477 chars)
- `test:server/router/api/v1/space_service_test.go#TestSpaceInvitationDeclineRevokeAndSelectedRole` (1432 chars)
- `test:store/test/memo_share_test.go#TestMemoShareAuthorizedDeletion` (1369 chars)
- `test:store/test/space_test.go#TestSpaceStoreMembershipGuards` (1309 chars)
- `test:server/router/api/v1/test/authz_test.go#TestAuthorizerPrivateInstanceRegistration` (1232 chars)
- `test:core/access/memo_test.go#TestCheckMemoReadInvalidStateFailsClosed` (1062 chars)
- `test:server/router/api/v1/test/memo_service_test.go#TestAssignedMemoCommentListingUsesMemoLocalReadAccess` (1028 chars)
- `test:store/test/space_test.go#TestSpaceMemoAccessDoesNotFlowAcrossCommentRelation` (949 chars)
- `test:core/access/memo_test.go#TestCheckMemoReadMemoLocalAudiences` (924 chars)
- `test:core/access/memo_test.go#TestInstanceAdminIsMemoSuperuser` (776 chars)
- `test:server/router/api/v1/test/memo_service_test.go#TestGetMemoCommentUsesMemoLocalReadAccessAndConcealsCon...` (737 chars)

Removed (5, first 5):

- `test:server/router/api/v1/test/memo_service_test.go#TestCreateMemoCommentInheritsParentVisibility`
- `test:server/router/api/v1/test/memo_service_test.go#TestGetMemoCommentRequiresParentReadAccess`
- `test:server/router/api/v1/test/memo_share_service_test.go#TestGetSharedMemo_ExcludesParentAndRelations`
- `test:server/router/rss/rss_test.go#TestPrivateInstanceDisablesRSS`
- `test:server/router/rss/rss_test.go#TestPublicRSSExcludesComments`

## ui observations

Top 15 changed (by differing lines, then size change):

- `ui:pub:bob:rss_explore_signed_in` (4 lines)
- `ui:pub:guest:rss_explore~http` (4 lines)
- `ui:pub:guest:rss_user_alice` (4 lines)
- `ui:pub:guest:rss_user_bob` (4 lines)
- `ui:priv:admin:get_memo_private` (4 lines)
- `ui:pub:admin:get_memo_private` (4 lines)
- `ui:priv:guest:ui_share_private_files` (4 lines)
- `ui:priv:guest:ui_share_protected_files` (4 lines)
- `ui:pub:guest:ui_share_private_files` (4 lines)
- `ui:pub:guest:ui_share_protected_files` (4 lines)
- `ui:priv:admin:spaces_list` (4 lines)
- `ui:priv:alice:spaces_list` (4 lines)
- `ui:pub:admin:spaces_list` (4 lines)
- `ui:pub:alice:spaces_list` (4 lines)
- `ui:pub:guest:list_attachments_private_memo` (4 lines)

Top 10 added (by size):

- `ui:priv:guest:instance_setting_access` (157 chars)
- `ui:pub:guest:instance_setting_access` (155 chars)
- `ui:priv:admin:ui_memo_alice_private_files` (146 chars)
- `ui:pub:admin:ui_memo_alice_private_files` (145 chars)
- `ui:priv:guest:instance_profile_access_mode` (117 chars)
- `ui:pub:guest:instance_profile_access_mode` (115 chars)
- `ui:priv:alice:route_api_v1_users_alice_spaceInvitations` (106 chars)
- `ui:pub:alice:route_api_v1_users_alice_spaceInvitations` (105 chars)
- `ui:priv:bob:spaces_list` (72 chars)
- `ui:pub:bob:spaces_list` (71 chars)

## screenshots

Top 15 changed (by differing lines, then size change):

- `shot:priv:alice:user_alice` (53 lines)
- `shot:pub:alice:user_alice` (53 lines)
- `shot:priv:alice:editor_visibility` (50 lines)
- `shot:priv:alice:home` (50 lines)
- `shot:pub:alice:editor_visibility` (50 lines)
- `shot:pub:alice:home` (50 lines)
- `shot:priv:admin:setting_system` (47 lines)
- `shot:pub:admin:setting_system` (47 lines)
- `shot:priv:alice:share_panel` (46 lines)
- `shot:pub:alice:share_panel` (46 lines)
- `shot:priv:alice:memo_visibility_menu` (45 lines)
- `shot:pub:alice:memo_visibility_menu` (45 lines)
- `shot:priv:alice:explore` (45 lines)
- `shot:pub:alice:explore` (45 lines)
- `shot:pub:bob:explore` (44 lines)

## issues

Top 15 added (by size):

- `issue:#6128` (2162 chars)
- `issue:#6099` (2129 chars)
- `issue:#6130` (2112 chars)
- `issue:#6116` (2085 chars)
- `issue:#6164` (2069 chars)
- `issue:#6042` (1872 chars)
- `issue:#6123` (1713 chars)
- `issue:#6308` (1691 chars)
- `issue:#6140` (1227 chars)
- `issue:#6131` (1092 chars)
- `issue:#6087` (1091 chars)
- `issue:#6290` (850 chars)
- `issue:#6183` (846 chars)
- `issue:#6303` (500 chars)
- `issue:#6302` (412 chars)

## pull requests

Top 2 changed (by differing lines, then size change):

- `pr:#6068` (2 lines)
- `pr:#6101` (2 lines)

Top 15 added (by size):

- `pr:#6315` (2101 chars)
- `pr:#6155` (2094 chars)
- `pr:#6313` (2091 chars)
- `pr:#6225` (2087 chars)
- `pr:#6312` (2085 chars)
- `pr:#6334` (2078 chars)
- `pr:#6266` (2077 chars)
- `pr:#6330` (2077 chars)
- `pr:#6260` (2064 chars)
- `pr:#6121` (2063 chars)
- `pr:#6249` (2063 chars)
- `pr:#6333` (2063 chars)
- `pr:#6331` (2058 chars)
- `pr:#6103` (1814 chars)
- `pr:#6243` (1748 chars)

## git diff -M over the slice paths

`79 files changed, 11502 insertions(+), 4096 deletions(-)`

Name-status counts: {'M': 21, 'A': 31, 'R': 18, 'D': 9} over 106 paths.

Deleted: `server/router/api/v1/attachment_service.go`, `server/router/api/v1/authz.go`, `server/router/api/v1/authz_test.go`, `server/router/api/v1/memo_attachment_service.go`, `server/router/api/v1/memo_relation_service.go`, `server/router/api/v1/test/memo_service_test.go`, `server/router/fileserver/fileserver_test.go`, `server/router/rss/rss.go`, `server/router/rss/rss_test.go`

Renames (first 15):

- `server/router/api/v1/acl_config.go -> server/api/v1/acl_config.go`
- `server/router/api/v1/acl_config_test.go -> server/api/v1/acl_config_test.go`
- `server/router/api/v1/instance_service.go -> server/api/v1/instance_service.go`
- `server/router/api/v1/memo_service.go -> server/api/v1/memo_service.go`
- `server/router/api/v1/memo_service_comments.go -> server/api/v1/memo_service_comments.go`
- `server/router/api/v1/memo_service_converter.go -> server/api/v1/memo_service_converter.go`
- `server/router/api/v1/memo_service_filter.go -> server/api/v1/memo_service_filter.go`
- `server/router/api/v1/memo_service_query.go -> server/api/v1/memo_service_query.go`
- `server/router/api/v1/memo_share_service.go -> server/api/v1/memo_share_service.go`
- `server/router/api/v1/memo_update_helpers.go -> server/api/v1/memo_update_helpers.go`
- `server/router/api/v1/reaction_service.go -> server/api/v1/reaction_service.go`
- `server/router/api/v1/test/memo_share_service_test.go -> server/api/v1/test/memo_share_service_test.go`
- `server/router/api/v1/test/user_email_visibility_test.go -> server/api/v1/test/user_email_visibility_test.go`
- `server/router/api/v1/user_service.go -> server/api/v1/user_service.go`
- `server/router/api/v1/user_service_converters.go -> server/api/v1/user_service_converters.go`

Largest churn:

- `server/api/v1/test/memo_service_test.go` +1392 -0
- `server/fileserver/fileserver_test.go` +1027 -0
- `server/api/v1/space_service.go` +764 -0
- `server/router/api/v1/test/memo_service_test.go` +0 -753
- `server/api/v1/attachment_service.go` +656 -0
- `server/router/fileserver/fileserver_test.go` +0 -601
- `server/api/v1/memo_attachment_service.go` +520 -0
- `server/api/v1/space_service_test.go` +501 -0
- `store/db/sqlite/space.go` +501 -0
- `server/router/api/v1/attachment_service.go` +0 -455
- `server/{router => }/api/v1/memo_service.go` +204 -236
- `server/router/rss/rss.go` +0 -439
- `server/{router => }/fileserver/fileserver.go` +218 -193
- `proto/api/v1/space_service.proto` +400 -0
- `store/test/space_test.go` +381 -0
