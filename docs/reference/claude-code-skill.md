# Claude Code Skill: `writing-unitysvc-services`

This repository ships a [Claude Code](https://claude.com/claude-code) **skill**
that tells Claude how to write UnitySVC services: which recipe to start from,
the rules the tools enforce, the order of the checks, and what their errors
mean. For the fields and rules themselves it links to these docs rather than
copying them.

With the skill installed, Claude reads it whenever you ask it to add, change,
regenerate or troubleshoot a service in a seller repository, or mention things
like BYOK, a gateway `base_url`, connectivity tests or `usvc seller specs`
commands. You do not need to name it.

## Source

The skill is the file
[`skills/writing-unitysvc-services/SKILL.md`](https://github.com/unitysvc/unitysvc-sellers/blob/main/skills/writing-unitysvc-services/SKILL.md)
in this repository. Fixes go there, as a pull request.

## Install

A Claude Code skill is a folder holding a `SKILL.md`. Claude Code finds skills
in two places that matter here:

| Location | Scope |
|---|---|
| `<repo>/.claude/skills/<skill-name>/` | one repository; everyone who clones it gets the same version |
| `~/.claude/skills/<skill-name>/` | every session of your user account |

### In your seller repository (recommended)

From the root of the repository:

```bash
mkdir -p .claude/skills
git clone --depth 1 https://github.com/unitysvc/unitysvc-sellers.git /tmp/unitysvc-sellers
cp -r /tmp/unitysvc-sellers/skills/writing-unitysvc-services .claude/skills/
rm -rf /tmp/unitysvc-sellers
git add .claude/skills/writing-unitysvc-services
git commit -m "Add the writing-unitysvc-services skill"
```

To update it, run the same commands again and commit the difference.

### For your user account

```bash
mkdir -p ~/.claude/skills
git clone --depth 1 https://github.com/unitysvc/unitysvc-sellers.git /tmp/unitysvc-sellers
cp -r /tmp/unitysvc-sellers/skills/writing-unitysvc-services ~/.claude/skills/
rm -rf /tmp/unitysvc-sellers
```

A copy here is not pinned to any repository; copy it again from time to time.

### Check

Ask Claude Code *"What skills are available?"*; `writing-unitysvc-services`
should be listed.

## What it asks of Claude

The skill is strict about two things:

1. **The checks run in order, and all of them pass** before a service is called
   ready: `usvc seller specs validate`, `usvc seller specs format`,
   `usvc seller specs run-tests`, then, after `usvc seller specs upload`,
   `usvc seller services run-tests`. See [test a service](../tasks/testing.md)
   and [publish](../tasks/publish.md).
2. **Every service with a channel has a connectivity test**, from a preset
   unless you are a trusted or partner seller. See
   [connectivity tests](documents.md#connectivity-tests).

Submitting and making a service public are left to you: Claude does them only
when asked. To skip the checks, for a quick draft, say so, for example *"just
write the listing; skip the checks for now"*.

The commands that reach the platform need your key in
`UNITYSVC_SELLER_API_KEY` ([quick start](../quickstart.md)).

## Reporting problems

If Claude gets something wrong while using the skill, open an issue or a pull
request against `skills/writing-unitysvc-services/SKILL.md` with the request
you gave, what Claude did, what you expected, and any error messages from the
`usvc seller` commands.
