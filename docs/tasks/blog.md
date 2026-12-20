# Write Blog Posts

A seller can submit tutorials to the UnitySVC blog. You write and submit a
post; UnitySVC staff publish or reject it.

## Post folders

Each post is a folder named by its slug:

```
blogs/my-post/
├── post.json
├── content.md
└── cover.png        # optional
```

```json
{
  "slug": "my-post",
  "title": "Use UnitySVC with something",
  "excerpt": "One or two sentences for the list page.",
  "tags": ["tutorial"],
  "banner": "cover.png"
}
```

`slug` and `title` are required. `banner` is a file in the folder or an https
URL. The author shown is your account's name. Local images and files linked from
`content.md` are uploaded with the post; raw HTML is not shown.

## Upload, preview, submit

```bash
usvc seller blogs validate -d blogs/my-post
usvc seller blogs upload -d blogs/my-post
usvc seller blogs show my-post
usvc seller blogs submit my-post
```

A new post is a `draft`. Preview it on the site at `/blog/my-post`, signed in to
your account, then submit it; it is `pending` until staff publish or reject it.
A rejected post returns to `draft`. `upload --submit` uploads and submits in one
command. In CI, `upload --since origin/main` sends only the posts your branch
changed.

## Change a published post

Uploading a published post again saves a **revision**. Readers keep seeing the
published version; preview the revision at `/blog/my-post?preview=true`, submit
it, and staff publish or reject it. Changing a submitted post or revision returns
it to `draft`, so submit it again.

A post is matched by its slug, which cannot change: a new slug creates a new
post. Delete a post that has not been published with
`usvc seller blogs delete my-post`. An archived post can no longer be changed.
