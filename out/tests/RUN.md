# testgen run: share link on a memo (R2)

Context: 3000 of 3000 estimated tokens, 61 items kept, 56 dropped. Brain only, no repo access.

Context ids used:
- code:R1:proto/api/v1/memo_service.proto@81c54b0#MemoService.CreateMemoShare
- code:R1:proto/api/v1/memo_service.proto@81c54b0#MemoService.DeleteMemoShare
- code:R1:proto/api/v1/memo_service.proto@81c54b0#MemoService.GetSharedMemo
- code:R1:proto/api/v1/memo_service.proto@81c54b0#MemoShare
- code:R1:server/router/api/v1/acl_config.go@a9233cb#AuthBootstrapMethods
- code:R1:server/router/api/v1/memo_attachment_service.go@0734476#APIV1Service.ListMemoAttachments
- code:R1:server/router/api/v1/user_service_stats.go@6468706#APIV1Service.ListAllUserStats
- code:R1:server/router/fileserver/fileserver.go@63c4dc1#FileServerService.checkAttachmentPermission
- code:R1:store/db/sqlite/memo_share.go@ab46679#DB.CreateMemoShare
- code:R1:store/db/sqlite/memo_share.go@ab46679#DB.ListMemoShares
- code:R1:store/memo_share.go@709da93#MemoShare
- code:R1:web/src/hooks/useMemoShareQueries.ts@9d7f924#memoShareKeys
- code:R2:core/access/memo.go@a2a9a91#CheckMemoReadContext
- code:R2:server/api/v1/memo_share_service.go@bf3c5ea#APIV1Service.GetSharedMemo
- code:R2:store/db/sqlite/memo_share.go@f0f25c9#DB.ListMemoShares
- code:R2:store/db/sqlite/memo_share.go@f0f25c9#createSQLiteMemoShare
- code:R2:web/src/hooks/useMemoShareQueries.ts@9d7f924#memoShareKeys
- doc:R1:configuration/environment-variables.mdx#public-and-private-mode
- doc:R1:getting-started.mdx#5-understand-visibility
- doc:R1:usage/sharing.mdx#share-links
- doc:R1:usage/sharing.mdx#visibility-levels
- doc:R2:docs/design/multi-spaces.md#read-access-and-distribution
- doc:R2:docs/design/multi-spaces.md#security-invariants
- doc:R2:faq.mdx#can-i-disable-public-memos
- doc:R2:usage/attachments.mdx#access-to-managed-files
- doc:R2:usage/sharing.mdx#share-links
- doc:R2:usage/spaces.mdx#placement-and-visibility
- issue:#5196
- pr:#1824
- test:R1:server/router/api/v1/test/memo_share_service_test.go#TestGetSharedMemo_ReturnsNotFoundForExpiredShare
- test:R1:server/router/fileserver/fileserver_test.go#TestServeAttachmentFile_ShareTokenRejectsCommentAttachment
- test:R2:server/api/v1/test/memo_service_test.go#TestAssignedMemoCommentListingUsesMemoLocalReadAccess
- test:R2:server/api/v1/test/memo_service_test.go#TestInstanceAdminIsSuperuserForNamedMemoOperations
- test:R2:server/api/v1/test/memo_share_service_test.go#TestGetSharedMemo_IncludesReactions
- test:R2:server/fileserver/fileserver_test.go#TestServeAttachmentFile_ShareTokenRejectsCommentAttachment
- ui:R1:priv:admin:share_on_alice_private
- ui:R1:priv:alice:create_share_expiring
- ui:R1:priv:alice:share_on_public_memo
- ui:R1:priv:guest:create_share
- ui:R1:priv:guest:flip_share_after_back_private
- ui:R1:priv:guest:revoke_after
- ui:R1:priv:guest:shared_memo_bad_token
- ui:R1:priv:guest:shared_memo_private_valid
- ui:R1:priv:guest:shared_memo_protected_valid
- ui:R1:pub:admin:share_on_alice_private
- ui:R1:pub:alice:create_share_expiring
- ui:R1:pub:alice:share_on_public_memo
- ui:R1:pub:bob:comment_on_private
- ui:R1:pub:bob:create_share_on_alice_memo
- ui:R1:pub:bob:get_memo_private
- ui:R1:pub:guest:comment_on_public
- ui:R1:pub:guest:create_share
- ui:R1:pub:guest:flip_share_after_back_private
- ui:R1:pub:guest:flip_share_while_protected
- ui:R1:pub:guest:get_memo_private
- ui:R1:pub:guest:react_on_public
- ui:R1:pub:guest:revoke_after
- ui:R1:pub:guest:shared_memo_bad_token
- ui:R1:pub:guest:shared_memo_private_valid
- ui:R1:pub:guest:shared_memo_protected_valid
- ui:R2:priv:admin:share_on_alice_private
- ui:R2:priv:alice:create_share_expiring
- ui:R2:priv:alice:share_on_public_memo
- ui:R2:priv:alice:share_panel
- ui:R2:priv:alice:share_panel_created
- ui:R2:priv:bob:create_share_on_alice_memo
- ui:R2:priv:guest:create_share
- ui:R2:priv:guest:flip_share_after_back_private
- ui:R2:priv:guest:revoke_after
- ui:R2:priv:guest:shared_memo_bad_token
- ui:R2:priv:guest:shared_memo_private_valid
- ui:R2:priv:guest:shared_memo_protected_valid
- ui:R2:pub:admin:share_on_alice_private
- ui:R2:pub:alice:create_share_expiring
- ui:R2:pub:alice:revoke_delete_share
- ui:R2:pub:alice:share_on_public_memo
- ui:R2:pub:alice:share_panel
- ui:R2:pub:alice:share_panel_created
- ui:R2:pub:bob:comment_on_private
- ui:R2:pub:bob:create_share_on_alice_memo
- ui:R2:pub:bob:shared_memo_private_valid
- ui:R2:pub:guest:comment_on_public
- ui:R2:pub:guest:create_share
- ui:R2:pub:guest:flip_share_after_back_private
- ui:R2:pub:guest:flip_share_while_protected
- ui:R2:pub:guest:get_memo_private
- ui:R2:pub:guest:react_on_public
- ui:R2:pub:guest:revoke_after
- ui:R2:pub:guest:shared_memo_bad_token
- ui:R2:pub:guest:shared_memo_private_valid
- ui:R2:pub:guest:shared_memo_protected_valid

| attempt | result | seconds |
|---|---|---|
| 1 | pass | 6.1 |

Final: GREEN. Total wall 17 s incl. model calls and containers.
