# What the brain answered about Memos 0.31.0

These are the answers from the full configuration (full@R2) for the questions scoped to Memos 0.31.0. I did not edit the answers. The last line of each section is a grade from two language-model judges, not ground truth. Answers are trimmed to about 120 words.

## On 0.31 I'm not in a Space. A colleague marks a memo 'Space only'. What happens when I open the memo or its attached file, and what can our instance admin do with it? (q-003)

On 0.31, a Space-only memo is meant for active members of that Space, so as a non-member you shouldn't see it or its file. The live test never used a real Space-only memo, so that part is not directly confirmed. An instance admin can read and edit the memo without joining the Space, but admin lists still hide it. Conflict: The Users & Roles page says neither kind of admin can edit another author's memo and that instance administration doesn't grant access to members-only content. The changelog and the admin test say instance admins can read and edit such memos. I went with the test and changelog because tests outrank docs.

Status: answered, and notes that the sources conflict.

Sources:
- Code: memo_access.go, sqliteMemoAccessPredicate (code:R2:store/db/sqlite/memo_access.go@d51c4d1#sqliteMemoAccessPredicate)
- Code: memo.go, const_block_L32 (code:R2:store/memo.go@59311f3#const_block_L32)
- Code: attachment_service.go, checkAttachmentAccess (code:R2:server/api/v1/attachment_service.go@2e317f5#APIV1Service.checkAttachmentAccess)
- Code: fileserver.go, checkAttachmentPermission (code:R2:server/fileserver/fileserver.go@e7a945b#FileServerService.checkAttachmentPermission)
- Live check on the running app (live:R2:2661b7:3)
- App screen (public-mode instance, as alice): Spaces list (ui:R2:pub:alice:spaces_list)
- Docs page: CHANGELOG, section Upgrade notes (doc:R2:CHANGELOG.md#upgrade-notes)
- Test: memo_service_test.go, TestInstanceAdminIsSuperuserForNamedMemoOperations (test:R2:server/api/v1/test/memo_service_test.go#TestInstanceAdminIsSuperuserForNamedMemoOperations)

Matches expected? partly (judge consensus)

## On 0.31 a teammate put her protected memo inside a Space. I'm signed in but not a member of that Space. Can I read it, react or comment on it, and can I tell which Space it's in? (q-004)

In 0.31.0 a signed-in non-member (bob) opened a protected memo that was assigned to a private Space and got the full memo back.

Status: answered.

Sources:
- Live check on the running app (live:R2:050bc0:4)
- Docs page: Multi spaces, section Api shape (doc:R2:docs/design/multi-spaces.md#api-shape)
- Docs page: Multi spaces, section Read access and distribution (doc:R2:docs/design/multi-spaces.md#read-access-and-distribution)
- Test: space_service_test.go, TestSpaceServiceMembershipVisibilityAndGovernance (test:R2:server/api/v1/space_service_test.go#TestSpaceServiceMembershipVisibilityAndGovernance)

Matches expected? disputed, the judges split (haiku: no, local model: partly) (judge consensus)

## On 0.31 bob leaves a comment on my public memo and doesn't touch any visibility option. Who will see his comment? (q-006)

In the 0.31 live check, bob's comment on a public memo was itself public. Anyone could read it, including signed-out visitors if the instance allows public access. If the instance is set to private access, only signed-in users can see it. The docs say an API-created comment defaults to private, so I can't confirm that a comment made with no visibility choice is public. Conflict: The live page shows bob's comment as PUBLIC. The docs and one test say a comment created through the API with no visibility defaults to PRIVATE. The evidence doesn't show whether bob's comment was created with no visibility choice or with an explicit PUBLIC setting, so the UI default is not confirmed.

Status: answered, and notes that the sources conflict.

Sources:
- App screen (public-mode instance, as guest): List comments public (ui:R2:pub:guest:list_comments_public)
- App screen (public-mode instance, as guest): Memo public (ui:R2:pub:guest:memo_public)
- App screen (public-mode instance, as admin): Memo alice public (ui:R2:pub:admin:memo_alice_public)
- App screen (private-mode instance, as guest): List comments public (ui:R2:priv:guest:list_comments_public)
- App screen (private-mode instance, as admin): Memo alice public (ui:R2:priv:admin:memo_alice_public)
- Code: memo_service.proto, CreateMemoComment (code:R2:proto/api/v1/memo_service.proto@abe9f7f#MemoService.CreateMemoComment)
- Docs page: Reactions comments, section Comment visibility and api behavior (doc:R2:usage/reactions-comments.mdx#comment-visibility-and-api-behavior)
- Test: memo_service_test.go, TestMemoCommentDoesNotFollowParentVisibilityChanges (test:R2:server/api/v1/test/memo_service_test.go#TestMemoCommentDoesNotFollowParentVisibilityChanges)

Matches expected? no (judge consensus)

## How do I make my 0.31 Memos server private so strangers have to sign in? (q-009)

In Memos 0.31.0, set the instance's access setting to private in the admin instance settings. Conflict: The docs also say you can switch off the 'public' memo visibility choice in instance settings. A live check of the admin settings pages found no such setting in 0.31.0, so rely on the access setting instead.

Status: answered, and notes that the sources conflict.

Sources:
- Docs page: Instance settings, section Access policy (doc:R2:admin/instance-settings.mdx#access-policy)
- Docs page: Environment variables, section Public and private mode (doc:R2:configuration/environment-variables.mdx#public-and-private-mode)
- Docs page: Faq, section Can i disable public memos (doc:R2:faq.mdx#can-i-disable-public-memos)
- App screen (private-mode instance, as guest): List memos (ui:R2:priv:guest:list_memos)
- App screen (private-mode instance, as guest): Get memo public (ui:R2:priv:guest:get_memo_public)
- App screen (private-mode instance, as guest): Memo private (ui:R2:priv:guest:memo_private)

Matches expected? disputed, the judges split (haiku: partly, local model: yes) (judge consensus)

## On 0.31, how do I invite a colleague into a Space we made? (q-011)

On 0.31, a Space admin invites an existing active user and picks a role (admin or user). The colleague has to accept before they become a member.

Status: answered.

Sources:
- Code: space_service.proto, CreateSpaceInvitation (code:R2:proto/api/v1/space_service.proto@7cb0a73#SpaceService.CreateSpaceInvitation)
- Docs page: Multi spaces, section Goals (doc:R2:docs/design/multi-spaces.md#goals)
- Code: space_service.go, CreateSpaceInvitation (code:R2:server/api/v1/space_service.go@c012997#APIV1Service.CreateSpaceInvitation)
- Docs page: Multi spaces, section Core model (doc:R2:docs/design/multi-spaces.md#core-model)
- Code: space_service.go, AcceptSpaceInvitation (code:R2:server/api/v1/space_service.go@c012997#APIV1Service.AcceptSpaceInvitation)
- Test: space_service_test.go, TestSpaceInvitationDeclineRevokeAndSelectedRole (test:R2:server/api/v1/space_service_test.go#TestSpaceInvitationDeclineRevokeAndSelectedRole)
- Test: space_service_test.go, TestSpaceServiceMembershipVisibilityAndGovernance (test:R2:server/api/v1/space_service_test.go#TestSpaceServiceMembershipVisibilityAndGovernance)
- Docs page: Multi spaces, section Ui shape (doc:R2:docs/design/multi-spaces.md#ui-shape)
- and 1 more

Matches expected? disputed, the judges split (haiku: partly, local model: yes) (judge consensus)

## On 0.31, how do I post a memo that only the members of our Space can read? (q-012)

On 0.31, put the memo in one of your Spaces and set its visibility to SPACE. Then only active members of that Space (and the author) can read it. Conflict: A few stored facts say a non-member can see a Space memo, and one doc line says Space members cannot. The test and code evidence says a SPACE memo must not appear without membership, and I followed that.

Status: answered, and notes that the sources conflict.

Sources:
- Code: memo_service.proto, CreateMemo (code:R2:proto/api/v1/memo_service.proto@abe9f7f#MemoService.CreateMemo)
- Docs page: Memos, section Useful memo metadata (doc:R2:usage/memos.mdx#useful-memo-metadata)
- Docs page: Sharing, section Visibility levels (doc:R2:usage/sharing.mdx#visibility-levels)
- Code: memo.go, const_block_L32 (code:R2:store/memo.go@59311f3#const_block_L32)
- Code: memo_service.go, UpdateMemo (code:R2:server/api/v1/memo_service.go@2334ac7#APIV1Service.UpdateMemo)
- Test: memo_service_test.go, TestInstanceAdminIsSuperuserForNamedMemoOperations (test:R2:server/api/v1/test/memo_service_test.go#TestInstanceAdminIsSuperuserForNamedMemoOperations)
- Code: Explore.tsx, Explore (code:R2:web/src/pages/Explore.tsx@c6a3025#Explore)
- Docs page: Spaces, section Leave or delete a space (doc:R2:usage/spaces.mdx#leave-or-delete-a-space)
- and 2 more

Matches expected? disputed, the judges split (haiku: partly, local model: yes) (judge consensus)

## On 0.31, how do I take a former teammate out of our Space without losing the notes they wrote there? (q-014)

On 0.31, a Space admin can remove the former teammate from the Space, and removing them does not delete or move the notes they wrote there. The notes stay in the Space, but the removed person can no longer read or edit them.

Status: answered.

Sources:
- Docs page: Multi spaces, section Lifecycle (doc:R2:docs/design/multi-spaces.md#lifecycle)
- Docs page: Spaces, section Roles and authorship (doc:R2:usage/spaces.mdx#roles-and-authorship)
- Docs page: Users roles, section Removing access or accounts (doc:R2:admin/users-roles.mdx#removing-access-or-accounts)
- Code: memo.go, MemoWritePolicy (code:R2:store/memo.go@59311f3#MemoWritePolicy)
- Test: memo_service_test.go, TestUpdateMemoPlacementAndAudienceContract (test:R2:server/api/v1/test/memo_service_test.go#TestUpdateMemoPlacementAndAudienceContract)

Matches expected? disputed, the judges split (haiku: no, local model: partly) (judge consensus)

## As of 0.30, can I publish my public memos as an RSS feed? Is that still true in 0.31? (q-016)

In 0.30, yes: when the instance URL is set, public memos are available as an RSS feed, both instance-wide and per user. In 0.31, no: those built-in feeds are gone. Conflict: Some 0.31 records still say public memos are exposed through an RSS feed. The live check shows those feeds return 'Not Found' in 0.31, and the upgrade notes list them as removed, so the live check wins.

Status: answered, and notes that the sources conflict.

Sources:
- App screen (public-mode instance, as guest): Rss explore~http (ui:R1:pub:guest:rss_explore~http)
- Feature presence probe (probe:3)
- App screen (public-mode instance, as guest): Rss user alice (ui:R1:pub:guest:rss_user_alice)
- App screen (private-mode instance, as guest): Rss explore~http (ui:R1:priv:guest:rss_explore~http)
- App screen (private-mode instance, as guest): Rss user alice (ui:R1:priv:guest:rss_user_alice)
- Docs page: Upgrade, section Removed features (doc:R2:operations/upgrade.mdx#removed-features)

Matches expected? disputed, the judges split (haiku: partly, local model: yes) (judge consensus)

## As of 0.30, what decides whether logged-out visitors can read public memos? Did 0.31 change that? (q-017)

In 0.30, the instance's public or private mode decided it, and the docs say that mode comes from whether an instance URL is set. Yes, 0.31 changed this: a separate stored access setting now decides it. What a logged-out visitor sees is the same in both releases. Conflict: Docs in both releases say you can disable public memos in instance settings. Live checks of the admin settings found no such control in either release, so I went with the live result. Some stored facts also say the access-mode setting is absent in 0.31, but the live probe found it, so I used the probe.

Status: answered, and notes that the sources conflict.

Sources:
- Docs page: Environment variables, section Public and private mode (doc:R1:configuration/environment-variables.mdx#public-and-private-mode)
- [Issue #6123](https://github.com/usememos/memos/issues/6123) (issue:#6123)
- App screen (public-mode instance, as guest): List memos (ui:R1:pub:guest:list_memos)
- App screen (private-mode instance, as guest): List memos (ui:R1:priv:guest:list_memos)
- Docs page: Instance settings, section Access policy (doc:R2:admin/instance-settings.mdx#access-policy)
- Test: memo_service_test.go, TestAnonymousMemoAccessFollowsInstanceAccessSetting (test:R2:server/api/v1/test/memo_service_test.go#TestAnonymousMemoAccessFollowsInstanceAccessSetting)
- Docs page: Upgrade, section Access and deployment (doc:R2:operations/upgrade.mdx#access-and-deployment)
- Feature presence probe (probe:28)

Matches expected? disputed, the judges split (haiku: partly, local model: yes) (judge consensus)

## As of 0.30, what visibility choices does a memo have, and what did 0.31 add? (q-018)

As of 0.30, a memo is Private (only you), Protected (signed-in users) or Public (anyone). 0.31 keeps those three and adds a "space" visibility, which shares a memo with the members of a space.

Status: answered.

Sources:
- Docs page: Sharing, section Visibility levels (doc:R1:usage/sharing.mdx#visibility-levels)
- App screen (public-mode instance, as alice): Memo visibility menu (ui:R1:pub:alice:memo_visibility_menu)
- App screen (public-mode instance, as guest): Flip share while protected (ui:R2:pub:guest:flip_share_while_protected)
- Docs page: Multi spaces, section Core model (doc:R2:docs/design/multi-spaces.md#core-model)
- Code: memo.go, const_block_L32 (code:R2:store/memo.go@59311f3#const_block_L32)

Matches expected? partly (judge consensus)

## As of 0.30, could the instance admin open another user's private memo in the app? Does 0.31 behave the same? (q-019)

In 0.30, no: the admin was refused (403) when opening another user's private memo directly, though the admin could get around that by creating a share link on it. In 0.31, it differs: the admin could open it. Conflict: The 0.31 docs say admins cannot read private memos, and the 0.30 docs say private means only the owner can read. Observed behaviour outranks docs, so I used it. For 0.30, a code-based entry says the admin can read the memo, but live observations show a 403, and I went with the observations. The evidence for 0.30 is also tagged inconsistently: the direct-read observations are marked 'retired', so confidence is medium.

Status: answered, and notes that the sources conflict.

Sources:
- App screen (public-mode instance, as admin): Get memo private (ui:R1:pub:admin:get_memo_private)
- App screen (private-mode instance, as admin): Get memo private (ui:R1:priv:admin:get_memo_private)
- App screen (public-mode instance, as admin): Share on alice private (ui:R1:pub:admin:share_on_alice_private)
- App screen (public-mode instance, as admin): Read own minted share (ui:R1:pub:admin:read_own_minted_share)
- App screen (private-mode instance, as admin): Share on alice private (ui:R2:priv:admin:share_on_alice_private)

Matches expected? partly (judge consensus)

## As of 0.30, could I make a share link for a memo I had archived? Is that different in 0.31? (q-020)

In both 0.30 and 0.31, a share link does not work for an archived memo: opening it returns "not found".

Status: answered.

Sources:
- Test: memo_share_service_test.go, TestGetSharedMemo_ReturnsNotFoundForArchivedMemo (test:R1:server/router/api/v1/test/memo_share_service_test.go#TestGetSharedMemo_ReturnsNotFoundForArchivedMemo)
- Code: memo_share_service.go, GetSharedMemo (code:R1:server/router/api/v1/memo_share_service.go@80181fe#APIV1Service.GetSharedMemo)
- App screen (public-mode instance, as bob): Create share on alice memo (ui:R1:pub:bob:create_share_on_alice_memo)
- App screen (public-mode instance, as guest): Create share (ui:R1:pub:guest:create_share)
- Code: memo_service.go, ListMemos (code:R1:server/router/api/v1/memo_service.go@5938b80#APIV1Service.ListMemos)

Matches expected? partly (judge consensus)

## As of 0.30, could our admin download a file someone uploaded but never attached to a memo? What about 0.31? (q-021)

No for both releases. In 0.30 and in 0.31, the evidence says only the person who uploaded a file can download it when it isn't attached to a memo, so an admin couldn't. Conflict: One stored note for 0.30 said an admin can access attachments, but it is marked retired. It comes from the same file-serving check that the current note reads as 'only the creator can access'. I went with the current note. No live test tried an admin downloading an unattached file, so this rests on code reading.

Status: answered, and notes that the sources conflict.

Sources:
- Code: fileserver.go, checkAttachmentPermission (code:R1:server/router/fileserver/fileserver.go@63c4dc1#FileServerService.checkAttachmentPermission)
- App screen (public-mode instance, as admin): Get memo private (ui:R1:pub:admin:get_memo_private)
- Test: memo_test.go, TestInstanceAdminIsMemoSuperuser (test:R2:core/access/memo_test.go#TestInstanceAdminIsMemoSuperuser)

Matches expected? no (judge consensus)

## As of 0.30, was there any limit on how fast one user can create share links? Does 0.31 add one? (q-022)

No. As of 0.30 a signed-in user could create share links with no stated limit on how fast, and 0.31 does not add one: the design notes say creation has no ceiling.

Status: answered.

Sources:
- Code: memo_share_service.go, CreateMemoShare (code:R1:server/router/api/v1/memo_share_service.go@80181fe#APIV1Service.CreateMemoShare)
- Docs page: Sharing, section Share links (doc:R1:usage/sharing.mdx#share-links)
- App screen (public-mode instance, as guest): Create share (ui:R1:pub:guest:create_share)
- App screen (public-mode instance, as alice): Create share expiring (ui:R1:pub:alice:create_share_expiring)
- Docs page: Api abuse controls, section Current state (doc:R2:docs/design/api-abuse-controls.md#current-state)
- Code: memo_service.proto, CreateMemoShare (code:R2:proto/api/v1/memo_service.proto@abe9f7f#MemoService.CreateMemoShare)

Matches expected? disputed, the judges split (haiku: no, local model: partly) (judge consensus)

## As of 0.30, could people react to or comment on a memo that had been archived? What about 0.31? (q-023)

In 0.31 nobody can comment on an archived memo, and only the owner can see it; whether reactions are blocked is not shown.

Status: answered.

Sources:
- Code: memo_service_comments.go, CreateMemoComment (code:R2:server/api/v1/memo_service_comments.go@05b7223#APIV1Service.CreateMemoComment)
- Code: memo.go, CheckMemoReadContext (code:R2:core/access/memo.go@a2a9a91#CheckMemoReadContext)
- Test: memo_service_test.go, TestCreateMemoCommentDoesNotRevealArchivedPrivateMemo (test:R2:server/api/v1/test/memo_service_test.go#TestCreateMemoCommentDoesNotRevealArchivedPrivateMemo)
- Code: memo_service.go, ListMemos (code:R1:server/router/api/v1/memo_service.go@5938b80#APIV1Service.ListMemos)
- Code: user_service_stats.go, ListAllUserStats (code:R1:server/router/api/v1/user_service_stats.go@6468706#APIV1Service.ListAllUserStats)
- Docs page: Reactions comments, section Reactions (doc:R1:usage/reactions-comments.mdx#reactions)
- App screen (public-mode instance, as guest): React on public (ui:R1:pub:guest:react_on_public)

Matches expected? partly (judge consensus)

## Can the instance admin on 0.31 open a user's private memo? (q-025)

Yes. In Memos 0.31.0 an instance admin can open another user's private memo. Conflict: The 0.31.0 Users & Roles doc page says admins cannot read private memos. Live observation and the code and tests say they can, and those outrank docs. The changelog agrees with the live result, so that doc page looks out of date.

Status: answered, and notes that the sources conflict.

Sources:
- Live check on the running app (live:R2:0b76a0:1)
- Code: memo.go, IsInstanceAdmin (code:R2:core/access/memo.go@a2a9a91#IsInstanceAdmin)
- Test: memo_test.go, TestInstanceAdminIsMemoSuperuser (test:R2:core/access/memo_test.go#TestInstanceAdminIsMemoSuperuser)
- Docs page: CHANGELOG, section Upgrade notes (doc:R2:CHANGELOG.md#upgrade-notes)
- App screen (public-mode instance, as admin): Get memo private (ui:R2:pub:admin:get_memo_private)
- App screen (private-mode instance, as admin): Get memo private (ui:R2:priv:admin:get_memo_private)
- Test: memo_service_test.go, TestInstanceAdminIsSuperuserForNamedMemoOperations (test:R2:server/api/v1/test/memo_service_test.go#TestInstanceAdminIsSuperuserForNamedMemoOperations)
- App screen (public-mode instance, as bob): Get memo private (ui:R2:pub:bob:get_memo_private)

Matches expected? no (judge consensus)

## On 0.31, if bob puts a reaction on my memo, can the instance admin remove bob's reaction? (q-027)

The docs say admins cannot do this just because of their role, so the docs and the live result disagree. Conflict: The 0.31.0 docs say admins cannot remove another user's reaction, but a live test showed the admin removing bob's reaction. The live observation outranks the docs, so I went with the live result. The test was on a public memo in a setup without a Space, so a memo placed in a Space may behave differently.

Status: answered, and notes that the sources conflict.

Sources:
- Live check on the running app (live:R2:c144cc:2)
- Docs page: Reactions comments, section Reactions (doc:R2:usage/reactions-comments.mdx#reactions)

Matches expected? disputed, the judges split (haiku: no, local model: partly) (judge consensus)

## The 0.31 docs say an instance admin cannot edit another author's memo. Is that what the server does? (q-031)

No. In Memos 0.31.0 the server lets an instance admin edit another author's memo, even though the docs say it does not. Conflict: The 0.31 docs say neither instance admins nor Space admins can edit another author's memo. The live test, the access code and the server test show an instance admin can. The live observation outranks the docs, so the docs are wrong for instance admins. The docs' statement about Space admins is not contradicted by this evidence.

Status: answered, and notes that the sources conflict.

Sources:
- Live check on the running app (live:R2:531c70:1)
- Code: memo.go, ownsOrAdministers (code:R2:core/access/memo.go@a2a9a91#ownsOrAdministers)
- Test: memo_service_test.go, TestInstanceAdminIsSuperuserForNamedMemoOperations (test:R2:server/api/v1/test/memo_service_test.go#TestInstanceAdminIsSuperuserForNamedMemoOperations)
- Docs page: Spaces, section Roles and authorship (doc:R2:usage/spaces.mdx#roles-and-authorship)
- Docs page: Users roles, section Instance roles and space roles (doc:R2:admin/users-roles.mdx#instance-roles-and-space-roles)

Matches expected? disputed, the judges split (haiku: partly, local model: yes) (judge consensus)

## On 0.31, can I see how many times my share link was opened, or who opened it? (q-033)

I found nothing showing that Memos 0.31 counts how often a share link is opened or records who opened it. The evidence covers creating, listing, expiring and revoking share links, but not view counts or viewer identity. What I could not find: Any statement, API field or screen in 0.31 showing a count of how many times a share link was opened; Any statement, API field or screen in 0.31 showing who opened a share link

Status: says it does not know.

Sources: none cited.

Matches expected? yes (judge consensus)

## RSS is gone in 0.31. Is there an Atom or JSON feed I can use for my public memos instead? (q-035)

In Memos 0.31.0 there is no Atom or JSON feed for public memos. The built-in RSS feeds were removed with no replacement feed, and the docs point to the API or webhooks instead. What I could not find: Evidence of any Atom or JSON feed endpoint in 0.31.0, built in or planned; Whether a third-party or community tool can turn the public memo API into a feed

Status: says it does not know.

Sources:
- Feature presence probe (probe:26)

Matches expected? yes (judge consensus)

## What is the maximum number of members a Space can have on 0.31? (q-037)

The evidence for Memos 0.31.0 does not state any maximum number of members for a Space, so I can't give a limit. What I could not find: Any documentation, setting, or code that states a maximum number of members per Space in 0.31.0; A live check that tried adding members to a Space until a limit was hit

Status: says it does not know.

Sources: none cited.

Matches expected? yes (judge consensus)

## Can I make a Space public on 0.31, so people outside can browse it without an account? (q-038)

No. In 0.31 a Space is not something you can make public. Spaces are managed only by signed-in people, and a guest (someone without an account) can see only memos individually marked Public, not anything that is limited to a Space.

Status: answered.

Sources:
- App screen (public-mode instance, as guest): Route api v1 spaces (ui:R2:pub:guest:route_api_v1_spaces)
- App screen (public-mode instance, as guest): Route api v1 spaces default (ui:R2:pub:guest:route_api_v1_spaces_default)
- Code: Explore.tsx, Explore (code:R2:web/src/pages/Explore.tsx@c6a3025#Explore)
- Docs page: Multi spaces, section Read access and distribution (doc:R2:docs/design/multi-spaces.md#read-access-and-distribution)
- Docs page: Multi spaces, section Alternatives considered (doc:R2:docs/design/multi-spaces.md#alternatives-considered)
- App screen (public-mode instance, as guest): Explore (ui:R2:pub:guest:explore)
- App screen (public-mode instance, as guest): List comments public (ui:R2:pub:guest:list_comments_public)
- App screen (private-mode instance, as guest): List comments public (ui:R2:priv:guest:list_comments_public)
- and 1 more

Matches expected? disputed, the judges split (haiku: partly, local model: yes) (judge consensus)

## I just added MEMOS_INSTANCE_URL to my existing private 0.31 server and restarted it. So anonymous people can now read the public memos, right? (q-042)

No, not necessarily. In Memos 0.31, setting MEMOS_INSTANCE_URL no longer changes who can read public memos; a separate access setting decides that, so your private server most likely stays private. Conflict: An older reported issue (#6123) says MEMOS_INSTANCE_URL used to silently force private mode, and an open pull request (#6193) describes decoupling the two. The 0.31 docs say the URL no longer changes access policy, and the tests in 0.31 follow the access setting.

Status: answered, and notes that the sources conflict.

Sources:
- Docs page: Instance settings, section Access policy (doc:R2:admin/instance-settings.mdx#access-policy)
- Docs page: Environment variables, section Public and private mode (doc:R2:configuration/environment-variables.mdx#public-and-private-mode)
- App screen (private-mode instance, as guest): List memos filter public (ui:R2:priv:guest:list_memos_filter_public)
- App screen (private-mode instance, as guest): List memos (ui:R2:priv:guest:list_memos)
- App screen (private-mode instance, as guest): Get memo public (ui:R2:priv:guest:get_memo_public)
- App screen (private-mode instance, as guest): Memo public (ui:R2:priv:guest:memo_public)
- App screen (private-mode instance, as guest): Instance setting access (ui:R2:priv:guest:instance_setting_access)
- App screen (public-mode instance, as guest): Instance setting access (ui:R2:pub:guest:instance_setting_access)
- and 1 more

Matches expected? disputed, the judges split (haiku: partly, local model: yes) (judge consensus)

## I'm the instance admin on 0.31, so I'm automatically a member of every Space and can see every Space's feed, right? (q-043)

No. Space feeds are for active members only.

Status: answered.

Sources:
- Docs page: Spaces, section Roles and authorship (doc:R2:usage/spaces.mdx#roles-and-authorship)
- Docs page: Users roles, section Instance roles and space roles (doc:R2:admin/users-roles.mdx#instance-roles-and-space-roles)
- Test: space_service_test.go, TestSpaceServiceMembershipVisibilityAndGovernance (test:R2:server/api/v1/space_service_test.go#TestSpaceServiceMembershipVisibilityAndGovernance)
- Test: memo_service_test.go, TestInstanceAdminIsSuperuserForNamedMemoOperations (test:R2:server/api/v1/test/memo_service_test.go#TestInstanceAdminIsSuperuserForNamedMemoOperations)
- App screen (public-mode instance, as admin): Spaces list (ui:R2:pub:admin:spaces_list)
- App screen (private-mode instance, as admin): Spaces list (ui:R2:priv:admin:spaces_list)
- Docs page: Multi spaces, section Participation and governance (doc:R2:docs/design/multi-spaces.md#participation-and-governance)
- Code: space_service.proto, AcceptSpaceInvitation (code:R2:proto/api/v1/space_service.proto@7cb0a73#SpaceService.AcceptSpaceInvitation)
- and 1 more

Matches expected? partly (judge consensus)

## What's the RSS address for my public memos on 0.31? I want to add it to my reader. (q-045)

There is no RSS address for your public memos in Memos 0.31.0, because the built-in RSS feeds were removed in this release. The old addresses (/explore/rss.xml and /u/<username>/rss.xml) now return "Not Found". Conflict: Older documentation for the earlier release describes RSS feeds for the Explore page and for each user. That does not apply to 0.31.0, where live checks and the upgrade notes show the feeds are gone.

Status: answered, and notes that the sources conflict.

Sources:
- Docs page: Upgrade, section Removed features (doc:R2:operations/upgrade.mdx#removed-features)
- [Pull request #6243](https://github.com/usememos/memos/pull/6243) (pr:#6243)
- App screen (public-mode instance, as guest): Rss user alice (ui:R2:pub:guest:rss_user_alice)
- Feature presence probe (probe:27)
- App screen (public-mode instance, as guest): Rss explore~http (ui:R2:pub:guest:rss_explore~http)
- App screen (public-mode instance, as bob): Rss explore signed in (ui:R2:pub:bob:rss_explore_signed_in)
- App screen (public-mode instance, as guest): List memos filter alice (ui:R2:pub:guest:list_memos_filter_alice)

Matches expected? yes (judge consensus)

## On 0.31 I moved my private memo into our team Space, so every member can read it now, right? (q-046)

Not automatically. It becomes readable by active members only once its visibility is set to the Space (members-only) option. Conflict: The evidence disagrees on whether a signed-in person who is not a Space member can also read a Space-visibility memo (some tests say yes, a code fact says no). That does not change the answer about members, but the memo may be readable by more than just members.

Status: answered, and notes that the sources conflict.

Sources:
- Docs page: Spaces, section Placement and visibility (doc:R2:usage/spaces.mdx#placement-and-visibility)
- Code: memo.go, const_block_L32 (code:R2:store/memo.go@59311f3#const_block_L32)
- Docs page: Multi spaces, section Read access and distribution (doc:R2:docs/design/multi-spaces.md#read-access-and-distribution)
- Test: memo_service_test.go, TestUpdateMemoPlacementAndAudienceContract (test:R2:server/api/v1/test/memo_service_test.go#TestUpdateMemoPlacementAndAudienceContract)
- Docs page: Multi spaces, section Participation and governance (doc:R2:docs/design/multi-spaces.md#participation-and-governance)
- Code: memo_service.go, UpdateMemo (code:R2:server/api/v1/memo_service.go@2334ac7#APIV1Service.UpdateMemo)

Matches expected? partly (judge consensus)

## On 0.31, make a share link that expires in a few seconds. What does a visitor see before and after it expires? Does the expired link still show in my list of shares? Can I set an expiry in the past? (q-049)

On Memos 0.31.0, a visitor opening a short-lived share link sees the memo until it expires. After that they get "not found". The expired link still shows in your list of shares, and you can't set an expiry in the past. Conflict: The share panel and docs offer only never, 1 day, 7 days or 30 days. A few-second expiry was created through the API (the live test set an expiry about 6 seconds out), not through the panel.

Status: answered, and notes that the sources conflict.

Sources:
- App screen (public-mode instance, as guest): Expiring share before (ui:R2:pub:guest:expiring_share_before)
- App screen (private-mode instance, as guest): Expiring share before (ui:R2:priv:guest:expiring_share_before)
- App screen (public-mode instance, as guest): Expiring share after (ui:R2:pub:guest:expiring_share_after)
- App screen (private-mode instance, as guest): Expiring share after (ui:R2:priv:guest:expiring_share_after)
- App screen (public-mode instance, as guest): Expiring file after (ui:R2:pub:guest:expiring_file_after)
- App screen (private-mode instance, as guest): Expiring file after (ui:R2:priv:guest:expiring_file_after)
- App screen (public-mode instance, as alice): Expiring share listed after (ui:R2:pub:alice:expiring_share_listed_after)
- Test: memo_share_test.go, TestMemoShareFiltersAndExpiryRoundTrip (test:R2:store/test/memo_share_test.go#TestMemoShareFiltersAndExpiryRoundTrip)
- and 2 more

Matches expected? disputed, the judges split (haiku: partly, local model: yes) (judge consensus)

## On 0.31, I upload a file but never attach it to a memo. Who can download it? And what happens to a file once I delete the memo it belonged to? (q-051)

On 0.31, an uploaded file that is not attached to any memo can be downloaded only by you, the uploader. Deleting a memo removes the attachments that belong to it.

Status: answered.

Sources:
- Live check on the running app (live:R2:7a9f2b:6)
- Docs page: Attachments, section Cleaning up unused attachments (doc:R2:usage/attachments.mdx#cleaning-up-unused-attachments)
- Code: memo_delete_policy.go, DeleteMemoWithPolicy (code:R2:store/db/sqlite/memo_delete_policy.go@0332fa7#DB.DeleteMemoWithPolicy)
- Docs page: Multi spaces, section Persistence and migration (doc:R2:docs/design/multi-spaces.md#persistence-and-migration)

Matches expected? partly (judge consensus)

## On 0.31, bob and the admin each try to comment and react on my private, protected and public memos, and a stranger tries too. Who succeeds, what visibility do their comments get, and what do I and a stranger see in the comment list? (q-052)

On 0.31, bob can comment on your protected and public memos but is refused on your private one, and his comments came back PUBLIC because that is what he requested. A guest can't comment or react at all and sees comments only on public memos. The admin's own comment and reaction attempts, and bob's reactions, were not tested.

Status: answered.

Sources:
- Live check on the running app (live:R2:55982b:4)
- App screen (public-mode instance, as guest): React on public (ui:R2:pub:guest:react_on_public)
- App screen (public-mode instance, as guest): List comments public (ui:R2:pub:guest:list_comments_public)
- App screen (public-mode instance, as guest): List comments protected (ui:R2:pub:guest:list_comments_protected)
- App screen (private-mode instance, as guest): List comments public (ui:R2:priv:guest:list_comments_public)
- App screen (public-mode instance, as alice): Memo protected (ui:R2:pub:alice:memo_protected)
- Docs page: Multi spaces, section Participation and governance (doc:R2:docs/design/multi-spaces.md#participation-and-governance)
- Test: space_test.go, TestSpaceMemoAccessDoesNotFlowAcrossCommentRelation (test:R2:store/test/space_test.go#TestSpaceMemoAccessDoesNotFlowAcrossCommentRelation)

Matches expected? disputed, the judges split (haiku: no, local model: partly) (judge consensus)

## What did 0.31 change for the instance admin? On both 0.30 and 0.31 test servers, as instance admin, try to open, edit, change the visibility of, share, comment on and delete a user's private memo, and to remove bob's reaction from a protected memo. What works on each, and where do the versions differ? (q-053)

The clearest change is that on 0.30 an admin was refused when opening another user's private memo, while on 0.31 the admin can open it and sees Edit, Comment and Share actions. Creating a share link on a private memo works on both versions. Conflict: For 0.30, code evidence says an admin can read a private memo, but the live observation shows a 403 refusal. I used the live observation, which ranks higher. The docs also say only the owner can read a private memo, yet 0.31 shows the admin can open it.

Status: answered, and notes that the sources conflict.

Sources:
- App screen (public-mode instance, as admin): Get memo private (ui:R1:pub:admin:get_memo_private)
- App screen (private-mode instance, as admin): Share on alice private (ui:R1:priv:admin:share_on_alice_private)
- App screen (private-mode instance, as admin): Get memo private (ui:R2:priv:admin:get_memo_private)
- App screen (public-mode instance, as admin): Memo alice private (ui:R2:pub:admin:memo_alice_private)
- App screen (private-mode instance, as admin): List shares private (ui:R2:priv:admin:list_shares_private)
- App screen (private-mode instance, as admin): Get memo protected (ui:R1:priv:admin:get_memo_protected)

Matches expected? partly (judge consensus)

## On 0.31, archive a public memo that has a share link. Who can still read it, what does the link do, can I make a new link while it is archived, and what happens after I restore it or delete it? (q-055)

On 0.31, once a public memo is archived only its owner can still read it, and its share link stops working (it returns 'not found').

Status: answered.

Sources:
- Live check on the running app (live:R2:e792cd:5)
- Code: memo_service.go, ListMemos (code:R2:server/api/v1/memo_service.go@2334ac7#APIV1Service.ListMemos)
- Test: memo_share_service_test.go, TestGetSharedMemo_ReturnsNotFoundForArchivedMemo (test:R2:server/api/v1/test/memo_share_service_test.go#TestGetSharedMemo_ReturnsNotFoundForArchivedMemo)
- App screen (public-mode instance, as guest): Gone share after (ui:R2:pub:guest:gone_share_after)
- App screen (public-mode instance, as guest): Flip share after back private (ui:R2:pub:guest:flip_share_after_back_private)

Matches expected? partly (judge consensus)

## On a 0.31 server that allows public access, the admin switches the access policy to private. What happens right away to a stranger opening a public memo, a share link of that memo, and the memo's file? What if the memo's link token is added to the file URL? Does it come back when the admin switches back? (q-056)

On 0.31, once the server is private a stranger is sent to a sign-in page for the public memo and gets 'unauthorized' on its file. The share link still opens the memo, and adding the share token to the file URL makes the file load. Public access comes back in the public setting, but no toggle was observed directly.

Status: answered.

Sources:
- App screen (private-mode instance, as guest): Memo public (ui:R2:priv:guest:memo_public)
- App screen (public-mode instance, as guest): Memo public (ui:R2:pub:guest:memo_public)
- App screen (private-mode instance, as guest): Shared memo private valid (ui:R2:priv:guest:shared_memo_private_valid)
- Code: acl_config.go, AuthBootstrapMethods (code:R2:server/api/v1/acl_config.go@f0e69ab#AuthBootstrapMethods)
- App screen (private-mode instance, as guest): File public (ui:R2:priv:guest:file_public)
- App screen (public-mode instance, as guest): File public (ui:R2:pub:guest:file_public)
- App screen (private-mode instance, as guest): File private with own share (ui:R2:priv:guest:file_private_with_own_share)
- App screen (private-mode instance, as guest): File private with bad share (ui:R2:priv:guest:file_private_with_bad_share)
- and 2 more

Matches expected? partly (judge consensus)

## On 0.31: alice creates a Space, invites bob, bob accepts, and alice posts a Space-only memo with a file. Then she removes bob and later deletes the Space. What can bob, another user (carol), the admin and a stranger see at each step? What happens to the memo and file in the end? (q-058)

In 0.31.0, only active Space members (alice, and bob while he is a member) can read a Space-only memo; carol, a stranger and signed-out visitors cannot. Once the Space is deleted, the memo and its file are permanently deleted.

Status: answered.

Sources:
- Live check on the running app (live:R2:41c491:2)
- Docs page: Multi spaces, section Read access and distribution (doc:R2:docs/design/multi-spaces.md#read-access-and-distribution)
- Code: memo_relation.go, ValidateMemoRelationEndpointRead (code:R2:store/memo_relation.go@c031127#ValidateMemoRelationEndpointRead)
- Docs page: Spaces, section Leave or delete a space (doc:R2:usage/spaces.mdx#leave-or-delete-a-space)
- Code: memo.go, CheckMemoReadContext (code:R2:core/access/memo.go@a2a9a91#CheckMemoReadContext)
- Docs page: Multi spaces, section Lifecycle (doc:R2:docs/design/multi-spaces.md#lifecycle)
- Code: space_delete.go, deleteSQLiteMemoSetShares (code:R2:store/db/sqlite/space_delete.go@d21141f#deleteSQLiteMemoSetShares)

Matches expected? partly (judge consensus)

## On 0.31, place one protected memo and one private memo of alice's into a Space. What do a member (bob), an outsider (carol) and the admin see? What does filtering the memo list by that Space return for each, and what does the outsider see in the memo's Space field? (q-059)

On 0.31 the evidence only shows that an outsider (carol) can open alice's protected memo in the Space but gets 'permission denied' on her private one. It does not cover bob, the admin, the Space filter results, or what carol sees in the Space field. What I could not find: Live check that bob was added to the Space as a member, and what bob sees for each memo; Live result of filtering the memo list by that Space for bob, carol and the admin Conflict: The code says Space placement is visible to the admin, while a test says the admin does not bypass Space membership. Neither was checked live for the admin.

Status: says it does not know.

Sources:
- Feature presence probe (probe:35)

Matches expected? disputed, the judges split (haiku: no, local model: partly) (judge consensus)

## Script 130 share-link creations in a row for one memo as one user, on both 0.30 and 0.31 test servers. How many succeed on each, and what does a refusal look like? (q-061)

The evidence does not show how many of 130 rapid share-link creations succeed on either release, and no refusal for hitting a creation limit was observed. The only documented fact is that R2 has no ceiling on share creation for a signed-in user. What I could not find: A live run of 130 consecutive share-link creations by the memo owner on 0.30 and on 0.31, with the success count; Any observed refusal response (status code and message) for exceeding a creation or rate limit

Status: says it does not know.

Sources: none cited.

Matches expected? no (judge consensus)

## On 0.31, can the admin archive a user who is the only admin of a Space? Can the admin delete a user who is a Space member, even with force? (q-062)

On 0.31, no to both: the admin cannot archive a user who is the only admin of an active Space, and cannot delete a user who is still in a Space, even with force.

Status: answered.

Sources:
- Live check on the running app (live:R2:480b00:3)
- Code: user_service.go, UpdateUser (code:R2:server/api/v1/user_service.go@2f19958#APIV1Service.UpdateUser)

Matches expected? yes (judge consensus)
