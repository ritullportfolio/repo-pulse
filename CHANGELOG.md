# Changelog

## Features

- Add local weekly digest script using the Claude Agent SDK (`8009ba5`)
- Add summary command combining prs and releases (#7) (`e06f31e`)
- Read default_repo from a TOML config file (`759e094`)
- Add --since filter to prs and releases (#5) (`55ebf32`)
- Add releases report (`bfb05f9`)
- Add --version flag (`ab1c655`)
- Add gh wrapper and prs command (`5efead5`)

## Fixes

- Show GitHub text in tables literally, not as rich markup (`310da45`)
- Search summary's PRs by exact cutoff time and cap the count (`5c27344`)
- Correct summary's oldest PR, latest release and N+ count (`323c52b`)
- Show the latest release in summary regardless of --since (`c4b68ea`)
- Isolate tests from the real config and close review gaps (#6) (`dfbf6cb`)
- Address pr-reviewer findings on --since (`d3d70bc`)

## Documentation

- Address review on CLAUDE.md (`24333de`)
- Add CLAUDE.md (`6fab4d8`)
- Add architecture diagrams (`d389c2b`)

## Chores

- Run pytest on every PR and make tests colour-proof (`0dc452b`)
- Review PRs once on open, drop the TypeScript paths example (`a3937bd`)
- Add scripts/changelog.sh to generate CHANGELOG.md with claude -p (`8a50c66`)
- Add pr-reviewer subagent (`2190507`)
- Address pr-reviewer findings on report modules (`230ba43`)
- Split reports into separate modules (`39ce140`)
- Add Claude Code hooks (`ee7e934`)
- Add the add-report skill (`cb19ab8`)
- Add the ship slash command (`8672146`)
- Add Claude permission rules (`ecf68d4`)

## Other

- Claude Code Review workflow (`a9c598b`)
- Claude PR Assistant workflow (`7698019`)
