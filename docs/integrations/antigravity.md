# Google Antigravity integration

## Free-first execution path

**Default coding agent: Google Antigravity Remote Agents on a personal Google Account Free plan.**

Google's current documentation lists Remote Agents as available on personal Google Accounts, including the Free plan. Free usage has a baseline quota that refreshes weekly; the quota can change with service capacity and task complexity. Remote Agents run in Google's managed cloud, work from a mobile browser, and can attach a GitHub repository. The Free plan does not include cloud Automations, so this team does not depend on scheduled Google-side workflows.

## Phone workflow

1. In this repository, create an issue with the **Agent task** template. Keep the task small, choose **Google Antigravity**, and set **Risk** to Low or Medium.
2. Open **Actions → Prepare agent task → Run workflow**.
3. Enter the issue number and base branch (**main** for a normal task).
4. Open the completed run and copy the **Validated agent task packet** from its summary. A Markdown artifact is also attached.
5. Open https://antigravity.google in your mobile browser and sign in with your personal Google Account.
6. Create a Remote project and attach this GitHub repository.
7. Paste the packet into the agent conversation. Ask it to create a task-specific branch and a pull request.
8. Review the PR and CI evidence in GitHub. Do not merge agent work without product-owner approval.

The packet workflow only reads a task issue and prepares a prompt. It never launches an agent, writes to GitHub, or consumes AI quota.

The provider-neutral coordinator represents Antigravity as manual-only. It returns `manual_required`; it does not report an active session, poll status, cancel a session, or submit a PR on Antigravity's behalf.

## Standard operating prompt

The generated task packet already includes the current task fields, repository rules, branch requirements, required validation, and a human merge gate. Do not replace it with a whole-repository prompt. Keep one primary agent per task. Use Antigravity subagents only for bounded independent research/review tasks that do not edit the same files.

## Free-tier safeguards

- Use the baseline Free quota only. Do not add a Gemini API key, enable paid AI-credit overages, buy credits, or upgrade.
- Stop when the free quota is exhausted; wait for its refresh or continue with a different already-free tool.
- Cloud Automations are not part of the Free plan; do not design around them.
- Remote Agents are launched manually by the product owner. No issue event automatically starts inference.

## Official documentation

- [Remote Agents and availability](https://antigravity.google/docs/remote-agents/)
- [Plans and AI credits](https://antigravity.google/docs/plans/)
- [Antigravity FAQ](https://antigravity.google/docs/faq/)
