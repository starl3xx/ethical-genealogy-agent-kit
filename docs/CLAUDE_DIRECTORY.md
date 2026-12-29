# Claude's plugin directory

Claude's directory gets an edition of its own. It has the skills, the commands, the tools and the guard. It leaves out the tests, the UI engine, the pictures and the manifests for other agents, because the directory checks every file of a plugin.

## Where it is

`tools/claude_directory.py` builds the edition from the files on `main`. After each change on `main`, the workflow `.github/workflows/plugin.yml` puts it on the branch `claude-directory`. Do not edit that branch by hand.

The README of the edition is [claude-directory/README.md](claude-directory/README.md). Its privacy policy is [PRIVACY.md](../PRIVACY.md).

## Submit it

1. Open [claude.ai/directory/manage](https://claude.ai/directory/manage), choose **Submit new**, then **Plugin bundle**.
2. Enter `starl3xx/ethical-genealogy-agent-kit@claude-directory` as the repository.
3. Choose **Validate**.

The edition runs Python on the person's computer, so the directory accepts it only from an organization with Verified status. A reviewer reads the guard and the tools that use archive keys.

## Change it

Change the kit as usual. To look at the edition first:

```bash
python3 tools/claude_directory.py build /tmp/claude-directory
claude plugin validate /tmp/claude-directory --profile directory --strict
```

If a text that the edition rewrites has changed, the build stops and names that text. Update it in `tools/claude_directory.py`.
