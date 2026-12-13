# What the brain answered about Memos 0.30.0

These are the answers from the full configuration (full@R1) for the questions scoped to Memos 0.30.0. I did not edit the answers. The last line of each section is a grade from two language-model judges, not ground truth. Answers are trimmed to about 120 words.

## We're on Memos 0.30. A colleague set one of her memos to 'protected'. Who can open it: me (I have an account), our admin, and someone who never logs in? (q-001)

In Memos 0.30.0, a protected memo can be opened by you and by the admin, as long as you are signed in.

Status: answered.

Sources:
- Live check on the running app (live:R1:e7648f:3)
- Docs page: Sharing, section Visibility levels (doc:R1:usage/sharing.mdx#visibility-levels)
- Code: memo_service.go, ListMemos (code:R1:server/router/api/v1/memo_service.go@5938b80#APIV1Service.ListMemos)
- App screen (public-mode instance, as admin): Setting member (ui:R1:pub:admin:setting_member)
- App screen (public-mode instance, as guest): Shared memo protected valid (ui:R1:pub:guest:shared_memo_protected_valid)
- Docs page: Sharing, section Share links (doc:R1:usage/sharing.mdx#share-links)

Matches expected? disputed, the judges split (haiku: partly, local model: yes) (judge consensus)

## We installed Memos 0.30 and never set an instance URL. A user posted a memo as 'public'. Can someone outside the company who isn't logged in read it? (q-002)

No. With no instance URL set, Memos 0.30.0 runs in private mode, and a person who isn't logged in gets an 'authentication required' error instead of the public memo. Conflict: The docs say a public memo is visible to guests, which is true only when the instance URL is set. The live tests on an instance without a URL show guests are blocked, so I went with the live tests.

Status: answered, and notes that the sources conflict.

Sources:
- App screen (private-mode instance, as guest): Get memo public (ui:R1:priv:guest:get_memo_public)
- App screen (private-mode instance, as guest): File public (ui:R1:priv:guest:file_public)
- Code: profile.go, AllowAnonymous (code:R1:internal/profile/profile.go@3015843#Profile.AllowAnonymous)
- Code: authz.go, CheckAccess (code:R1:server/router/api/v1/authz.go@2e517b4#Authorizer.CheckAccess)
- App screen (private-mode instance, as bob): Get memo public (ui:R1:priv:bob:get_memo_public)
- App screen (private-mode instance, as admin): Get memo public (ui:R1:priv:admin:get_memo_public)
- App screen (public-mode instance, as guest): Get memo public (ui:R1:pub:guest:get_memo_public)
- Live check on the running app (live:R1:c71be4:2)

Matches expected? disputed, the judges split (haiku: yes, local model: partly) (judge consensus)

## On Memos 0.30, when someone replies to my protected memo, who can see the reply? Can a reply be set to a different visibility than my memo? (q-005)

On Memos 0.30, a reply to your protected memo can be read by signed-in users but not by guests. A reply starts with the same visibility as your memo, and the evidence does not show a way to give it a different one. Conflict: An old issue reported that the API returned all replies regardless of visibility. It is a low-confidence report, and the live checks above showed guests being refused.

Status: answered, and notes that the sources conflict.

Sources:
- App screen (public-mode instance, as guest): List comments protected (ui:R1:pub:guest:list_comments_protected)
- App screen (private-mode instance, as guest): List comments protected (ui:R1:priv:guest:list_comments_protected)
- Code: memo_service_comments.go, ListMemoComments (code:R1:server/router/api/v1/memo_service_comments.go@8f62b43#APIV1Service.ListMemoComments)
- App screen (public-mode instance, as bob): Memo alice protected (ui:R1:pub:bob:memo_alice_protected)
- Test: memo_service_test.go, TestCreateMemoCommentInheritsParentVisibility (test:R1:server/router/api/v1/test/memo_service_test.go#TestCreateMemoCommentInheritsParentVisibility)
- [Pull request #4728](https://github.com/usememos/memos/pull/4728) (pr:#4728)
- Code: memo_service.go, UpdateMemo (code:R1:server/router/api/v1/memo_service.go@5938b80#APIV1Service.UpdateMemo)

Matches expected? disputed, the judges split (haiku: partly, local model: yes) (judge consensus)

## On 0.30 I sent a share link of one memo to a client who has no account. Do they have to log in, and what exactly can they see? (q-007)

They see the memo as it is, even if it is private or members-only, but only that memo.

Status: answered.

Sources:
- Code: memo_service.proto, GetSharedMemo (code:R1:proto/api/v1/memo_service.proto@81c54b0#MemoService.GetSharedMemo)
- Code: acl_config.go, PublicMethods (code:R1:server/router/api/v1/acl_config.go@a9233cb#PublicMethods)
- App screen (public-mode instance, as guest): Shared memo private valid (ui:R1:pub:guest:shared_memo_private_valid)
- App screen (private-mode instance, as guest): Shared memo private valid (ui:R1:priv:guest:shared_memo_private_valid)
- App screen (public-mode instance, as guest): Shared memo protected valid (ui:R1:pub:guest:shared_memo_protected_valid)
- App screen (public-mode instance, as guest): Shared memo bad token (ui:R1:pub:guest:shared_memo_bad_token)
- App screen (public-mode instance, as guest): Expiring share after (ui:R1:pub:guest:expiring_share_after)
- App screen (public-mode instance, as guest): Revoke after (ui:R1:pub:guest:revoke_after)
- and 1 more

Matches expected? partly (judge consensus)

## How do I give a friend a link to one memo that stops working after a week? We use 0.30. (q-008)

Yes. In Memos 0.30.0 you open the memo, use the Share section in the sidebar, and create a link that expires after 7 days.

Status: answered.

Sources:
- Docs page: Sharing, section Share links (doc:R1:usage/sharing.mdx#share-links)
- Code: MemoSharePanel.tsx, MemoSharePanel (code:R1:web/src/components/MemoDetailSidebar/MemoSharePanel.tsx@b276ad6#MemoSharePanel)
- App screen (public-mode instance, as guest): Expiring share before (ui:R1:pub:guest:expiring_share_before)
- App screen (public-mode instance, as guest): Expiring share after (ui:R1:pub:guest:expiring_share_after)
- Code: memo_service.proto, MemoShare (code:R1:proto/api/v1/memo_service.proto@81c54b0#MemoShare)
- Code: MemoSharePanel.tsx, formatExpiry (code:R1:web/src/components/MemoDetailSidebar/MemoSharePanel.tsx@b276ad6#formatExpiry)
- App screen (public-mode instance, as bob): Create share on alice memo (ui:R1:pub:bob:create_share_on_alice_memo)

Matches expected? disputed, the judges split (haiku: no, local model: yes) (judge consensus)

## How do I set up my 0.30 Memos so it's private? (q-010)

There is no admin switch to ban public memos, so for an instance-wide private setup the docs say to leave the instance URL setting (MEMOS_INSTANCE_URL) empty. Conflict: Old issue reports mention a 'disable public memos' setting, but the live admin screens and probes show it does not exist in 0.30.0. I went with the live evidence.

Status: answered, and notes that the sources conflict.

Sources:
- Code: memo_service.proto, CreateMemo (code:R1:proto/api/v1/memo_service.proto@81c54b0#MemoService.CreateMemo)
- Code: memo_service_converter.go, convertVisibilityFromStore (code:R1:server/router/api/v1/memo_service_converter.go@b949570#convertVisibilityFromStore)
- App screen (public-mode instance, as alice): Memo visibility menu (ui:R1:pub:alice:memo_visibility_menu)
- Code: memo_service.proto, Visibility (code:R1:proto/api/v1/memo_service.proto@81c54b0#Visibility)
- Feature presence probe (probe:12)
- App screen (public-mode instance, as admin): Setting memo (ui:R1:pub:admin:setting_memo)
- Docs page: Environment variables, section Practical guidance (doc:R1:configuration/environment-variables.mdx#practical-guidance)
- Docs page: Getting started, section 5 understand visibility (doc:R1:getting-started.mdx#5-understand-visibility)
- and 2 more

Matches expected? disputed, the judges split (haiku: partly, local model: yes) (judge consensus)

## I sent a share link by mistake on 0.30. How do I cancel it and how fast does it stop working? (q-013)

In Memos 0.30.0 you can revoke a share link from the memo's detail page, and it stops working right away. A live test showed the link returning 'not found' after it was revoked.

Status: answered.

Sources:
- Docs page: Sharing, section Share links (doc:R1:usage/sharing.mdx#share-links)
- Code: memo_service.proto, DeleteMemoShare (code:R1:proto/api/v1/memo_service.proto@81c54b0#MemoService.DeleteMemoShare)
- App screen (public-mode instance, as guest): Revoke after (ui:R1:pub:guest:revoke_after)
- App screen (private-mode instance, as guest): Revoke after (ui:R1:priv:guest:revoke_after)
- App screen (public-mode instance, as guest): Create share (ui:R1:pub:guest:create_share)
- Code: memo_service.proto, MemoShare (code:R1:proto/api/v1/memo_service.proto@81c54b0#MemoShare)
- Test: memo_share_service_test.go, TestGetSharedMemo_ReturnsNotFoundForExpiredShare (test:R1:server/router/api/v1/test/memo_share_service_test.go#TestGetSharedMemo_ReturnsNotFoundForExpiredShare)
- App screen (public-mode instance, as guest): Flip share after back private (ui:R1:pub:guest:flip_share_after_back_private)
- and 1 more

Matches expected? partly (judge consensus)

## The 0.30 sharing page says a memo's Share section has an 'Open image' option to turn the memo into a picture for a chat app. I can't find that on my memo page. How do I make the picture, and is it the same thing as a share link? (q-015)

In Memos 0.30.0 there is no 'Open image' option in a Share section; the picture feature is an icon button called 'Share as image' on the memo page, and it is separate from share links. Conflict: The docs say the Share section offers 'Open image', but the live app shows an icon button named 'Share as image' and no such section or label. I went with the live app.

Status: answered, and notes that the sources conflict.

Sources:
- App screen (public-mode instance, as alice): Share image dialog (ui:R1:pub:alice:share_image_dialog)
- App screen (public-mode instance, as alice): Share panel (ui:R1:pub:alice:share_panel)
- App screen (public-mode instance, as guest): Shared memo private valid (ui:R1:pub:guest:shared_memo_private_valid)
- Docs page: Sharing, section Share links (doc:R1:usage/sharing.mdx#share-links)
- Docs page: Sharing, section Share as image (doc:R1:usage/sharing.mdx#share-as-image)

Matches expected? disputed, the judges split (haiku: partly, local model: yes) (judge consensus)

## On 0.30, am I allowed, as instance admin, to revoke a share link that my colleague made for her own memo? (q-024)

Yes, on 0.30.0 an instance admin appears to be able to revoke a share link on a colleague's memo. This comes from the code and the admin's observed access to that memo's shares. Conflict: The interface notes for revoking, listing and creating share links say 'requires authentication as the memo creator', which suggests owner-only. Live behavior contradicts that wording for creating and listing, where admins succeed. The revoke code explicitly allows admins, so I treated the notes as outdated wording.

Status: answered, and notes that the sources conflict.

Sources:
- Code: memo_share_service.go, DeleteMemoShare (code:R1:server/router/api/v1/memo_share_service.go@80181fe#APIV1Service.DeleteMemoShare)
- Docs page: Sharing, section Share links (doc:R1:usage/sharing.mdx#share-links)
- App screen (public-mode instance, as admin): List shares private (ui:R1:pub:admin:list_shares_private)
- App screen (public-mode instance, as admin): Share on alice private (ui:R1:pub:admin:share_on_alice_private)
- App screen (public-mode instance, as alice): Revoke delete share (ui:R1:pub:alice:revoke_delete_share)
- App screen (public-mode instance, as bob): List shares private (ui:R1:pub:bob:list_shares_private)
- App screen (public-mode instance, as bob): Create share on alice memo (ui:R1:pub:bob:create_share_on_alice_memo)

Matches expected? disputed, the judges split (haiku: no, local model: partly) (judge consensus)

## My admin on 0.30 can post a comment on a user's private memo but cannot open that memo. Is an admin supposed to see private memos or not? (q-026)

In Memos 0.30.0, an admin is not supposed to open another user's private memo: the live app refuses with "permission denied". The odd part is that an admin can still comment on it or create a share link for it, and that link opens the memo. Conflict: Some code treats admins as allowed to see private content (attachments), and a stored fact says admin access is "yes". Live observation of the memo itself shows 403 for admins, and live observation outranks code and docs, so I went with "no". The retired code-based fact that an admin can comment on a private memo is not confirmed by a live test in this evidence, so I did not rely on it.

Status: answered, and notes that the sources conflict.

Sources:
- App screen (public-mode instance, as admin): Get memo private (ui:R1:pub:admin:get_memo_private)
- App screen (private-mode instance, as admin): Get memo private (ui:R1:priv:admin:get_memo_private)
- App screen (public-mode instance, as admin): Get memo public (ui:R1:pub:admin:get_memo_public)
- App screen (public-mode instance, as admin): Get memo protected (ui:R1:pub:admin:get_memo_protected)
- App screen (private-mode instance, as admin): Share on alice private (ui:R1:priv:admin:share_on_alice_private)
- App screen (public-mode instance, as bob): Get memo private (ui:R1:pub:bob:get_memo_private)
- Docs page: Sharing, section Visibility levels (doc:R1:usage/sharing.mdx#visibility-levels)
- Docs page: Getting started, section 5 understand visibility (doc:R1:getting-started.mdx#5-understand-visibility)
- and 2 more

Matches expected? disputed, the judges split (haiku: no, local model: partly) (judge consensus)

## The 0.30 docs say I can disable the PUBLIC visibility option in instance settings. Where exactly is that setting? (q-028)

In Memos 0.30.0 there is no such setting: I looked in the admin Settings pages and found no control to disable the PUBLIC visibility option, even though three docs pages say there is one. Conflict: The docs (FAQ, Sharing, Security pages) say PUBLIC visibility can be disabled in instance settings. The live admin Settings in 0.30.0 show no such control. The live observation outranks the docs, so the docs look wrong or ahead of the app.

Status: answered, and notes that the sources conflict.

Sources:
- App screen (public-mode instance, as admin): Setting system (ui:R1:pub:admin:setting_system)
- Feature presence probe (probe:12)
- App screen (private-mode instance, as admin): Setting system (ui:R1:priv:admin:setting_system)
- App screen (public-mode instance, as guest): Instance setting general (ui:R1:pub:guest:instance_setting_general)
- App screen (public-mode instance, as guest): Route api v1 instance settings ACCESS MODE (ui:R1:pub:guest:route_api_v1_instance_settings_ACCESS_MODE)
- Docs page: Faq, section Can i disable public memos (doc:R1:faq.mdx#can-i-disable-public-memos)
- Docs page: Sharing, section Safe sharing habits (doc:R1:usage/sharing.mdx#safe-sharing-habits)
- Docs page: Security, section Core recommendations (doc:R1:configuration/security.mdx#core-recommendations)

Matches expected? disputed, the judges split (haiku: partly, local model: yes) (judge consensus)

## The 0.30 sharing page says share links are only for top-level memos, not comments. Can I make a link for a comment? (q-029)

No. In Memos 0.30.0, share links can only be made for top-level memos, not for comments. Conflict: An old issue (0.21.0) describes sharing a public comment by link, but that predates the share-link feature in 0.30.0 and does not change this answer.

Status: answered, and notes that the sources conflict.

Sources:
- Docs page: Sharing, section Share links (doc:R1:usage/sharing.mdx#share-links)
- Test: memo_share_service_test.go, TestGetSharedMemo_ExcludesParentAndRelations (test:R1:server/router/api/v1/test/memo_share_service_test.go#TestGetSharedMemo_ExcludesParentAndRelations)
- Test: fileserver_test.go, TestServeAttachmentFile_ShareTokenRejectsCommentAttachment (test:R1:server/router/fileserver/fileserver_test.go#TestServeAttachmentFile_ShareTokenRejectsCommentAttachment)
- App screen (public-mode instance, as bob): Create share on alice memo (ui:R1:pub:bob:create_share_on_alice_memo)
- App screen (public-mode instance, as guest): Create share (ui:R1:pub:guest:create_share)

Matches expected? no (judge consensus)

## The 0.30 docs say reactions work on non-archived memos. Does the server actually refuse a reaction on an archived memo? (q-030)

I can't confirm from the evidence that the 0.30.0 server refuses a reaction on an archived memo. The docs say reactions are for non-archived memos, but nothing shows the server enforcing that. What I could not find: A live or test attempt in 0.30.0 by a signed-in user to react to an archived memo, with the server's response; Whether the add-reaction code in 0.30.0 calls the read-access check or has its own archived-memo check

Status: says it does not know.

Sources: none cited.

Matches expected? disputed, the judges split (haiku: no, local model: partly) (judge consensus)

## On Memos 0.30, how do I put one of my memos into a Space and invite my team to it? (q-032)

I looked and Memos 0.30.0 has no Spaces feature, so there is no way to put a memo into a Space or invite a team to one. What it does offer is memo visibility levels and share links. What I could not find: Any documentation or live screen showing a Spaces feature or team invitations in Memos 0.30.0

Status: says it does not know.

Sources:
- Feature presence probe (probe:11)

Matches expected? disputed, the judges split (haiku: partly, local model: yes) (judge consensus)

## Can I protect a 0.30 share link with a password? (q-034)

I found no sign that a Memos 0.30 share link can be password-protected. The share options I found are creating a link, setting an expiry, and revoking it. What I could not find: A direct check of the share creation screen or API for a password option. The evidence shows only expiry and revoke, and the 'password' hits are for sign-in and email settings.; The full text of the share request and share message definitions, which are only partly shown.

Status: says it does not know.

Sources: none cited.

Matches expected? disputed, the judges split (haiku: yes, local model: partly) (judge consensus)

## On 0.30 can I share a memo with just one named colleague, so that other signed-in people cannot read it? (q-036)

No. On Memos 0.30.0 a memo can be Private (only you), Protected (any signed-in user) or Public.

Status: answered.

Sources:
- Docs page: Sharing, section Visibility levels (doc:R1:usage/sharing.mdx#visibility-levels)
- Code: memo_service.proto, Visibility (code:R1:proto/api/v1/memo_service.proto@81c54b0#Visibility)
- Docs page: Getting started, section 5 understand visibility (doc:R1:getting-started.mdx#5-understand-visibility)
- Code: memo_service.go, ListMemos (code:R1:server/router/api/v1/memo_service.go@5938b80#APIV1Service.ListMemos)
- App screen (public-mode instance, as alice): Memo visibility menu (ui:R1:pub:alice:memo_visibility_menu)
- App screen (private-mode instance, as guest): Share protected (ui:R1:priv:guest:share_protected)
- App screen (public-mode instance, as bob): Create share on alice memo (ui:R1:pub:bob:create_share_on_alice_memo)

Matches expected? disputed, the judges split (haiku: partly, local model: yes) (judge consensus)

## I set my memo to 'protected' so only the people I pick can see it. How do I add Bob to that list on 0.30? (q-039)

In Memos 0.30.0 you can't pick specific people for a protected memo, so there's no way to add Bob to a list. 'Protected' means any signed-in user can see it, and Bob can already see it if he has an account.

Status: answered.

Sources:
- App screen (public-mode instance, as alice): Memo visibility menu (ui:R1:pub:alice:memo_visibility_menu)
- Docs page: Sharing, section Visibility levels (doc:R1:usage/sharing.mdx#visibility-levels)
- App screen (public-mode instance, as bob): Get memo protected (ui:R1:pub:bob:get_memo_protected)
- App screen (public-mode instance, as guest): Get memo protected (ui:R1:pub:guest:get_memo_protected)
- Docs page: Sharing, section Share links (doc:R1:usage/sharing.mdx#share-links)
- App screen (public-mode instance, as guest): Shared memo protected valid (ui:R1:pub:guest:shared_memo_protected_valid)
- App screen (public-mode instance, as bob): Create share on alice memo (ui:R1:pub:bob:create_share_on_alice_memo)

Matches expected? disputed, the judges split (haiku: partly, local model: yes) (judge consensus)

## My 0.30 server is in private mode, so every memo is private, right? Then why can other signed-in users still read each other's protected memos? (q-040)

No. In Memos 0.30.0, 'private mode' only stops anonymous visitors from seeing public memos. It does not make every memo private. Each memo keeps its own visibility, and 'protected' memos are meant to be readable by any signed-in user. Conflict: An old issue (#2313) reports protected memos not being visible to other members. The live observations and code show signed-in users can read them in 0.30.0, so the live result is used.

Status: answered, and notes that the sources conflict.

Sources:
- Docs page: Sharing, section Visibility levels (doc:R1:usage/sharing.mdx#visibility-levels)
- Code: memo_service.proto, Memo (code:R1:proto/api/v1/memo_service.proto@81c54b0#Memo)
- App screen (private-mode instance, as bob): Get memo protected (ui:R1:priv:bob:get_memo_protected)
- App screen (private-mode instance, as bob): Get memo private (ui:R1:priv:bob:get_memo_private)
- Code: memo_service.go, ListMemos (code:R1:server/router/api/v1/memo_service.go@5938b80#APIV1Service.ListMemos)
- Docs page: Faq, section Can i disable public memos (doc:R1:faq.mdx#can-i-disable-public-memos)

Matches expected? disputed, the judges split (haiku: partly, local model: yes) (judge consensus)

## I revoked the share link for my memo on 0.30, so the picture I made with 'Share as image' must be dead too, right? (q-041)

The link itself is confirmed dead on 0.30.0, but the evidence doesn't say whether a picture you already made with 'Share as image' stops working, so I can't confirm it. What I could not find: Whether 'Share as image' creates or uses a share link at all, or only renders the memo as a standalone image; What happens to an image you already saved or posted after a link is revoked Conflict: The docs place 'Open image' in a 'Share' section, but the live app shows an icon button named 'Share as image' and no such section. This does not change the answer about revocation.

Status: says it does not know.

Sources: none cited.

Matches expected? partly (judge consensus)

## On 0.30 I emptied MEMOS_INSTANCE_URL to make the server private, so all the share links I already handed out stopped working, right? (q-044)

Emptying MEMOS_INSTANCE_URL turns on private mode, but shared-memo routes stay open. Conflict: The sharing docs say share links sign attachment URLs so images and files load for anonymous viewers. The live test got 401 on the attachment request for a guest, in both public and private mode. I went with the live result.

Status: answered, and notes that the sources conflict.

Sources:
- Docs page: Environment variables, section Public and private mode (doc:R1:configuration/environment-variables.mdx#public-and-private-mode)
- Docs page: Getting started, section 5 understand visibility (doc:R1:getting-started.mdx#5-understand-visibility)
- Code: memo_service.proto, GetSharedMemo (code:R1:proto/api/v1/memo_service.proto@81c54b0#MemoService.GetSharedMemo)
- Code: acl_config.go, PublicMethods (code:R1:server/router/api/v1/acl_config.go@a9233cb#PublicMethods)
- App screen (private-mode instance, as guest): Shared memo private valid (ui:R1:priv:guest:shared_memo_private_valid)
- App screen (private-mode instance, as guest): Instance profile (ui:R1:priv:guest:instance_profile)
- Test: memo_share_service_test.go, TestGetSharedMemo_ReturnsNotFoundForExpiredShare (test:R1:server/router/api/v1/test/memo_share_service_test.go#TestGetSharedMemo_ReturnsNotFoundForExpiredShare)
- Docs page: Sharing, section Share links (doc:R1:usage/sharing.mdx#share-links)
- and 1 more

Matches expected? partly (judge consensus)

## If I delete a share link in 0.30, the attachments of that memo get deleted too, don't they? (q-047)

No. In 0.30.0, deleting a share link only revokes that link; the evidence shows it removes a share grant, not the memo, and nothing shows its attachments being deleted. I did not see a check of the attachments right after a revoke, though.

Status: answered.

Sources:
- Code: memo_service.proto, DeleteMemoShare (code:R1:proto/api/v1/memo_service.proto@81c54b0#MemoService.DeleteMemoShare)
- Code: memo_share.go, DeleteMemoShare (code:R1:store/memo_share.go@709da93#Store.DeleteMemoShare)
- App screen (public-mode instance, as alice): Revoke delete share (ui:R1:pub:alice:revoke_delete_share)
- App screen (public-mode instance, as guest): Revoke other share still works (ui:R1:pub:guest:revoke_other_share_still_works)
- Docs page: Sharing, section Share links (doc:R1:usage/sharing.mdx#share-links)
- Live check on the running app (live:R1:8beed0:5)

Matches expected? disputed, the judges split (haiku: partly, local model: yes) (judge consensus)

## On 0.30, the admin archives alice's account. What exactly does she get when she tries to sign in? Do her public memo, her share link and her file keep being served to strangers on a public-mode server and on a private-mode one? What changes when the admin restores her? (q-057)

The evidence shows the admin can archive alice on 0.30 and that her existing tokens and sessions stop working. It does not show the sign-in message, what strangers can still see afterwards, or what restoring changes. What I could not find: What alice sees when she signs in after being archived (the exact message or error).; Whether her public memo, share link and file are still served to strangers after her account is archived, on a public-mode server and on a private-mode one.

Status: says it does not know.

Sources: none cited.

Matches expected? disputed, the judges split (haiku: no, local model: partly) (judge consensus)

## On 0.30 the admin archives a user and later restores her. Does the access token she held before still work after the restore? If the admin resets her password, does the token she already holds keep working, and which password signs in? And does her token still work after she signs out? (q-063)

The evidence only shows that an archived user's access token is refused on 0.30. It does not show whether the token works again after a restore, whether it survives a password reset, which password signs in afterwards, or what sign-out does to it. What I could not find: A test or live check of restoring an archived user and then using the token she held before; A test or live check of the old token after an admin password reset

Status: says it does not know.

Sources: none cited.

Matches expected? no (judge consensus)

## On 0.30 the admin deletes a user who owns a public, a protected and a private memo (the public one has a file, the private one a share link), and who also left a comment and a reaction on alice's public memo. What happens to each of those things and to her signed-in session? (q-064)

The evidence does not show what happens to the user's three memos, the share link, the comment, the reaction or her signed-in session when an admin deletes her on 0.30. The only related evidence is that the delete step also cleans up her attachment files. What I could not find: Full delete-user code showing whether the user's memos (public, protected, private) are deleted or kept; What happens to her comment and reaction on alice's public memo when she is deleted

Status: says it does not know.

Sources: none cited.

Matches expected? disputed, the judges split (haiku: no, local model: yes) (judge consensus)

## On 0.30 bob puts a heart on alice's public memo and then sends the very same heart again. What does the second call return? Can a stranger, or bob himself, list the reactions of a memo through the reactions endpoint? And who may remove bob's reaction: carol, alice, bob, the admin? (q-065)

On 0.30 the repeated heart did not come back as a no-op: the second call failed with a server error (500, "failed to upsert reaction"). A signed-in user, bob included, can list a memo's reactions but a guest cannot, and only bob (and, per the code, an admin) can remove bob's reaction, not carol or alice.

Status: answered.

Sources:
- Live check on the running app (live:R1:4b98df:2)
- Code: reaction_service.go, DeleteMemoReaction (code:R1:server/router/api/v1/reaction_service.go@49d82bc#APIV1Service.DeleteMemoReaction)

Matches expected? disputed, the judges split (haiku: partly, local model: yes) (judge consensus)

## On 0.30 alice shares a private memo that has two files, flips it to public and back, removes the second file from the memo's file list, and then deletes the first file's record. What does the share link show after each step? What happens to the removed file and to the deleted one, and do the memo and the share survive? (q-066)

The evidence only confirms the starting point: a share link on a private memo opens for anyone, including signed-out visitors. It does not show what the link displays after the visibility flip, the file removal, or the file record deletion. What I could not find: What the share link shows after the memo is flipped to public and back to private; What the share link shows after the second file is removed from the memo's file list

Status: says it does not know.

Sources: none cited.

Matches expected? no (judge consensus)

## On 0.30 bob owns a public memo and sets a relation from it to a private memo of alice's that he cannot read. Is that accepted? What does alice then see on her side? And what does the same request return if the target id does not exist? (q-068)

Yes, on 0.30 the server accepted bob's relation to alice's private memo (200, empty reply), and alice sees the link on her private memo. If the target id does not exist, the same request fails with a 500 Internal Server Error.

Status: answered.

Sources:
- Live check on the running app (live:R1:dec316:3)
- App screen (public-mode instance, as bob): Get memo private (ui:R1:pub:bob:get_memo_private)

Matches expected? partly (judge consensus)

## On 0.30 alice archives one of her public memos. Can bob still comment on it, and what visibility does his comment get? While it is archived, can alice still edit its text and change its visibility? (q-070)

On 0.30, yes: bob could still comment on alice's archived public memo, and his comment was created as Public. Alice could also still edit the text and change the visibility (she switched it to Private) while the memo was archived. Conflict: Code says archived memos are only readable by their creator, which might suggest bob could not comment, but the live test shows his comment was accepted. The live observation is the stronger source.

Status: answered, and notes that the sources conflict.

Sources:
- Live check on the running app (live:R1:488051:2)
- Test: memo_service_test.go, TestCreateMemoCommentInheritsParentVisibility (test:R1:server/router/api/v1/test/memo_service_test.go#TestCreateMemoCommentInheritsParentVisibility)

Matches expected? disputed, the judges split (haiku: yes, local model: partly) (judge consensus)

## On 0.30 bob (a normal user) and the admin each try to edit text, change visibility, pin and archive alice's public memo. What does each get, and what does alice see afterwards? And what happens when alice herself sends a REST update with an unknown field name in the field list, with no updateMask in the query but fields in the JSON body, with no body at all, or with updateMask=content and a body without content? (q-072)

On 0.30, bob is refused (403 permission denied) on all four changes. Of alice's four update cases, only the one with no updateMask is covered, and the code says it is rejected.

Status: answered.

Sources:
- Live check on the running app (live:R1:c70181:2)
- Code: memo_service.go, UpdateMemo (code:R1:server/router/api/v1/memo_service.go@5938b80#APIV1Service.UpdateMemo)
- Code: memo_service.proto, UpdateMemoRequest (code:R1:proto/api/v1/memo_service.proto@81c54b0#UpdateMemoRequest)

Matches expected? no (judge consensus)

## On 0.30 what is the largest memo I can post? Try a text of exactly the limit and one over it in plain letters, then accented letters and Chinese characters just over half and a third of the limit. How is a comment over the limit refused, and can the admin lower or raise the limit through the API? (q-073)

On 0.30 the default limit is 8,192 bytes (8 KB), and an admin can read and change it through the API. The evidence cuts off before showing what happened to the over-limit, accented and Chinese tests or how a comment is refused, so I can't confirm those. What I could not find: Results of the accented-letter and Chinese-character posts at just over half and a third of the limit (the evidence is cut off).; The exact lengths of the plain-letter test texts and the full responses to them.

Status: says it does not know.

Sources:
- Feature presence probe (probe:5)

Matches expected? partly (judge consensus)

## On 0.30 what visibility does a memo get when I create it without one, or with a value the server does not know (for example SPACE)? What happens when I update a memo's visibility to a made-up value? And when bob comments on alice's protected memo without a visibility, or asks explicitly for PUBLIC, what does the comment get? Can a stranger comment or list the comments? (q-074)

On 0.30, a memo created with no visibility or with an unknown value like SPACE becomes PRIVATE, and a bogus visibility on update leaves it PRIVATE. Bob's comment on alice's protected memo becomes PROTECTED whether he omits visibility or asks for PUBLIC, and a stranger (guest) cannot comment or list the comments.

Status: answered.

Sources:
- Live check on the running app (live:R1:087207:1)
- App screen (public-mode instance, as guest): List comments protected (ui:R1:pub:guest:list_comments_protected)

Matches expected? yes (judge consensus)
