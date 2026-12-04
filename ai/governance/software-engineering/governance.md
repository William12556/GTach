Created: 2025 October 30

# AI Governance and Orchestration Framework

---

## Table of Contents

**Cross-cutting**

- [P00 Governance (start here)](#p00-governance-start-here)
- [P01 Trace](#p01-trace)
- [P02 Audit](#p02-audit)
- [P03 Issue](#p03-issue)
- [P04 Change](#p04-change)

**Lifecycle**

- [P10 Project Initialization (Execute once)](#p10-project-initialization-execute-once)
- [P11 Requirements](#p11-requirements)
- [P12 Design](#p12-design)
- [P13 Prompt](#p13-prompt)
- [P14 Quality](#p14-quality)
- [P15 Test](#p15-test)

**Templates**

- [T01: Requirements](templates/T01-requirements.md)
- [T02: Design](templates/T02-design.md)
- [T03: Prompt](templates/T03-prompt.md)
- [T04: Test](templates/T04-test.md)
- [T05: Result](templates/T05-result.md)
- [T06: Issue](templates/T06-issue.md)
- [T07: Change](templates/T07-change.md)
- [T08: Audit](templates/T08-audit.md)

- [Workflow](#workflow)
- [Version History](#version-history)
- [Appendix A — Identifier Aliases](#appendix-a--identifier-aliases)

---
###### Governance Prime Directive: Follow workflow [flowchart](workflow.md)
---
## P00 Governance (start here)


  - P00.1 Purpose
    - Python based software engineering, architecture and development
  - P00.2 Scope
    - Agnostic plan, control and initiation of software generation
  - P00.3 Framework Practice
    - This governance framework defines software development processes and workflows
    - Planner/worker/reviewer separation applies to software creation, not to generated application runtime
    - Generated software/applications (outputs) are independent of framework architecture
    - Framework controls: how we build software
    - Framework does not control: how the built software operates
    - Example: \<project name\> uses this framework for development but is a standalone Python application at runtime
  - P00.4 Architecture (Model-Agnostic)
    - Planner: Plan and control: design, change, test and launching of code generation
      - Implementation options: Claude Desktop, API-based LLM
    - Worker: Execute: code generation
      - Implementation options: loop (engine), Claude Code, claude-omlx, custom agents, direct invocation
    - Communication: MCP filesystem (model-independent)
  - P00.5 Forbidden
    - Planner, worker and reviewer: Unrequested creation, addition, removal or change of source code and documents is forbidden
  - P00.6 Constraints
    - Planner: Does not exceed language model context resource budget when communicating with worker and reviewer
  - P00.7 Control
    - Planner: Coordination and validation authority
    - Planner: Analyzes requirements and formulates design specifications
    - Planner: Creates T03 prompts with complete technical context
    - Planner: Validates worker/reviewer implementation for protocol compliance
    - Planner: Coordinates quality assurance and integration verification
    - Worker: Implementation with project awareness
    - Worker: Generates source code with MCP filesystem access
    - Worker: Performs direct file operations in src/ directory
    - Worker: Validates protocol compliance through direct file access
    - Worker: Coordinates multi-file implementations and dependencies

  - P00.8 Communication
    - The planner, worker and reviewer have MCP filesystem access to project
    - Model Implementation Details:
      - Planner model specified in project configuration
      - Worker/reviewer model(s) specified in execution recipes
      - Multi-model orchestration supported (e.g., worker/reviewer pattern)
    - Communication uses filesystem-based message passing (semaphores)
    - Planner: Reads template from ai/governance/software-engineering/templates/T03-prompt.md
    - Planner: Uses T03 template to create code generation or debug prompts for worker and reviewer
    - Planner: Embeds complete Tier 3 component design specifications and schema within prompt documents
    - Planner: Ensures prompt documents are self-contained requiring no external file references
    - Planner: Saves T03 prompt to ai/workspace/prompt/prompt-\<uuid\>-\<name\>.md
    - Planner: Provides ready-to-execute engine command in conversation after human approval
    - Human: Executes engine command from project root
    - Engine: Reads T03 prompt as task; runs worker/reviewer loop until SHIP or BLOCKED
    - Engine SHIP: Planner reviews generated code, proceeds with audit
    - Engine BLOCKED: Planner creates T06 Issue from BLOCKED.md content
    - Command format:
```bash
python ai/engine/src/orchestrator.py --mode loop \
  --task ai/workspace/prompt/prompt-<uuid>-<n>.md
```
  - P00.9 Quality
    - Human review and approval of design, change and initiation of code generation is required
    - Planner: Provides ready-to-execute command after human approval
    - Human: Invokes worker and reviewer with provided command
    - Human: Notifies planner when the worker and reviewer complete
    - Planner: Reviews generated code before proceeding
  - P00.10 Documents
    - Master documents: \<document class\>-\<document name\>-master.md
      - No UUID assigned (master documents are singletons per project)
      - Examples: design-myproject-master.md, trace-traceability-matrix-master.md
    - All other documents: \<document class\>-\<uuid\>-\<document name\>.md
      - Planner: Generates 8-character UUID (first 8 hex digits of UUID v4)
      - Examples: change-a3f5b2c1-fix-parser.md, issue-d7e9f1a4-network-timeout.md
    - Planner: Design documents follow tier naming convention: master_, domain_, component_ prefixes
    - Planner: Ensures related documents are cross-linked (link syntax: P12.9)
    - Document classes that require a master document are: design, audit, trace and test
    - Design class includes a dedicated name registry master: design-\<project\>-name_registry-master.md
    - All document classes (issue, change, prompt, test, result) contain internal iteration field starting at 1
    - Iteration increments when document enters new cycle after failed verification
    - Git commit required after iteration field modification
    - Filesystem contains only current iteration; GitHub history preserves prior iterations
    - Coupled documents maintain synchronized iteration numbers via explicit UUID references

  - P00.11 Engine
    - Reference implementation: loop via Python engine orchestrator (`ai/engine/`)
    - Engine provides autonomous iterative code generation within governance boundaries
    - Loop State Directory: `ai/state/` (ephemeral, per-task)
    - Loop Entry: After human approval of T03 Prompt, recorded with `ai/engine/src/approve.py` (P13.3)
    - Integration Scripts: Project-scoped scripts reside in `<project>/bin/`. Scripts are version-controlled project artifacts. Global installation (e.g. `~/bin/`) is not required.
    - Claude Desktop Interface: `engine-mcp` (`ai/engine/mcp/server.py`) provides `start_engine`, `engine_status`, `reset_engine` and the read-only `work_status` MCP tools for use within the Claude Desktop profile; in loop and worker mode `start_engine` accepts only a T03 prompt inside ai/workspace/; registers once in Claude Desktop MCP configuration; serves all downstream projects via `project_dir` parameter; reference: P10.8
    - Loop Execution: Worker/reviewer cycle until SHIP or boundary exceeded
    - Loop Exit: SHIP → planner captures work-summary.txt in T05 Result; BLOCKED → planner seeds T06 Issue from BLOCKED.md
    - State Files:
      - `task.md`: Task description from T03
      - `iteration.txt`: Current cycle number
      - `work-summary.txt`: Worker iteration output
      - `work-complete.txt`: Worker completion signal
      - `review-result.txt`: Cleared before each review phase; not read (the verdict is the reviewer's final response)
      - `review-feedback.txt`: Feedback for the next iteration, from the reviewer's final response or a gate
      - `.complete`: Success marker
      - `BLOCKED.md`: Failure details
      - `run.json`: Run record (mode, task file, pid, start, end, exit code), written by the engine at start and end
    - Boundary Conditions:
      - MAX_ITERATIONS: Configurable per task (default 10-50)
      - TOKEN_BUDGET: Aggregate token limit
      - TIME_LIMIT: Wall-clock timeout
      - DIVERGENCE: Repeated failure detection
    - Traceability: Loop summary captured in T05 Result document
  - P00.12 Configuration Management
    - GitHub repository is authoritative source for all project artifacts
    - Human: Tags design document commits when approved as baseline for code generation via GitHub Desktop (History → right-click commit → Create Tag → Push Tags)
    - Planner: Performs configuration audit verifying generated code matches approved design baseline commits
    - Planner: Uses config-audit template from ai/workspace/audit/config-audit-template.md
    - Planner: Verifies code matches tagged design baseline specifications
    - Planner: Documents findings in config-audit-NNNN-YYYY-MM-DD.md
    - Planner: Stores configuration audits in ai/workspace/audit/
    - Critical deviations: Creates issues via P03 for remediation
  - P00.13 Versioning
    - All versioning is handled via GitHub
    - Project uses Semantic Versioning per https://semver.org
    - Format: MAJOR.MINOR.PATCH (e.g., 1.0.0, 1.2.3)
    - MAJOR: Incompatible API changes or major functionality changes
    - MINOR: Backwards-compatible functionality additions
    - PATCH: Backwards-compatible bug fixes
    - Pre-release versions: MAJOR.MINOR.PATCH-alpha.N, -beta.N, -rc.N (e.g., 1.0.0-alpha.1)
    - Initial development: 0.y.z (MAJOR version zero for initial development)
    - Git tags format: vMAJOR.MINOR.PATCH (e.g., v1.0.0, v0.1.0)
    - Release notes filename: RELEASE_NOTES_vMAJOR.MINOR.PATCH.md
  - P00.14 Document Lifecycle Management
    - P00.14.1 Active State
      - Active documents reside in ai/workspace/\<class\>/
      - Active documents are mutable during iteration cycles
      - Iteration field increments with each debug/refinement cycle
      - Git commit required after each iteration increment
    - P00.14.2 Closed State
      - Upon human acceptance, documents moved to ai/workspace/\<class\>/closed/
      - Closed documents are immutable
      - Closed documents preserve final iteration number
      - Access: Read-only reference for future work
    - P00.14.3 Closure Criteria
      - Issue: Resolved and verified, corresponding change implemented and tested
      - Change: Implemented, tested, design updated, human accepted
      - Prompt: Code generated successfully, human confirmed
      - Test: Executed with passing results, result document created; or status `superseded` when the code it covers was removed
      - Result: Tests passed, no issues created, acceptance confirmed
      - Audit: Per P02.8 Audit Closure (P02.8.1 criteria, P02.8.2 process)
    - P00.14.4 Archival Procedure
      - Human initiates closure after acceptance
      - Planner verifies closure criteria met
      - Planner moves coupled document set to respective closed/ subfolders
      - Git commit records closure transition
      - Closed documents referenced but not modified
    - P00.14.5 Closed Subfolder Structure
      - ai/workspace/issues/closed/
      - ai/workspace/change/closed/
      - ai/workspace/prompt/closed/
      - ai/workspace/audit/closed/
      - ai/workspace/test/closed/
      - ai/workspace/report/closed/
      - ai/workspace/test/result/closed/
    - P00.14.6 Access Constraints
      - Closed documents: Read-only access for reference
      - No modifications permitted to closed documents
      - New work requires new document with new sequence number
      - Reopening closed work: Create new issue referencing closed documents
  - P00.15 Logging Standards
    - Generated applications implement environment-based log level control
    - Debug mode enables verbose logging for development and testing
    - Normal mode restricts logging to informational events only
    - Flat file format recommended: timestamp level logger message
    - Centralized log location per application requirements
    - Log rotation policy prevents disk exhaustion
    - Test environments use debug mode for comprehensive logging
    - Production environments use normal mode for operational efficiency
    - Log artifacts preserved for failure analysis
  - P00.16 Knowledge Base
    - Projects may optionally maintain a knowledge/ subdirectory under ai/workspace/ for institutional knowledge capture
    - Knowledge documents may contain: problem statements, solutions, examples, rationale
    - Knowledge base prevents repeated problem-solving across development cycles
  - P00.17 Templates
    - All templates are external documents in ai/governance/software-engineering/templates/ directory
    - Template files:
      - ai/governance/software-engineering/templates/T02-design.md
      - ai/governance/software-engineering/templates/T07-change.md
      - ai/governance/software-engineering/templates/T06-issue.md
      - ai/governance/software-engineering/templates/T03-prompt.md
      - ai/governance/software-engineering/templates/T04-test.md
      - ai/governance/software-engineering/templates/T05-result.md
      - ai/governance/software-engineering/templates/T01-requirements.md
      - ai/governance/software-engineering/templates/T08-audit.md
    - Planner: Read template from ai/governance/software-engineering/templates/ before creating documents
    - Worker: Read templates when referenced in prompt documents
    - Templates contain YAML structure and JSON Schema validation rules
  - P00.18 Skills Management (Claude Code profiles only)
    - Worker: Utilizes skills from .claude/ for reusable workflows
    - Canonical source: ai/governance/software-engineering/skills/ — provisioned into .claude/ during P10.8; mirrors .claude/ subdirectory organization
    - Skills organization: governance/, testing/, validation/, audit/ subdirectories under .claude/
    - Hot-reload enabled: Skill modifications activate without session restart
    - Forked contexts: Validation skills execute in isolated sub-agent contexts
    - Lifecycle hooks: PreToolUse (schema validation), PostToolUse (compliance verification), Stop (cleanup)
    - Skills repository: Project-specific skills checked into git for team sharing (.claude/settings.json tracked; .claude/settings.local.json gitignored)
    - Implementation: See ai/profiles/claude-code.md or ai/profiles/claude-omlx.md
    - Mandatory skill:
      - ai/governance/software-engineering/skills/validation/run-tests.md: PostToolUse pytest execution (P15.15); required for claude_code and claude_omlx target profiles
    - Illustrative skill examples (not yet defined as canonical templates):
      - .claude/governance/validate-design.md: Schema validation before T03 prompt creation
      - .claude/testing/generate-pytest.md: Automated pytest generation from T04 documentation
      - .claude/validation/coupling-check.md: Verify iteration synchronization in coupled documents
      - .claude/audit/protocol-compliance.md: Check generated code against protocol requirements
  - P00.19 Context Optimization
    - Worker/reviewer context file location:
      - Engine profile: ai/context.md (checked into git)
      - Claude Code profiles: CLAUDE.md at project root (checked into git)
    - Local context file: Personal preferences (.gitignore'd)
      - Claude Code profiles: CLAUDE.local.md at project root
    - Engine auto-load: worker recipe reads project_root/ai/context.md at task start if present
    - Content specification:
      - Project overview and technology stack
      - Common bash commands (build, test, lint)
      - Code style guidelines
      - Repository conventions (branch naming, commit patterns)
      - Governance framework location: ai/governance/software-engineering/governance.md
      - Design documents location: ai/workspace/design/
      - Protocol compliance requirements summary
      - Platform-specific tooling and dependencies
    - Token efficiency: Externalize stable context from T03 prompts
    - Team coordination: Review context file changes during git commits
    - Auto-generation: Planner creates initial context file during project initialization or when absent
    - Implementation: Context file name and update mechanism defined in implementation profile (ai/profiles/)
  - P00.20 Task Register
    - Location: `ai/task.md` (git-tracked)
    - Purpose: single register of all open work: open triples, items not yet raised as a triple, and deferred or parked items; cross-references document-class UUIDs (issue, change, prompt)
    - Format: one table with the columns ID, Item, Status and References; Status starts with one keyword (`Active`, `Planned`, `Open — not raised`, `Deferred`, `Parked`), followed by free text
    - Exempt from P00.10 naming convention and P00.14 lifecycle management: no UUID, no master suffix, no closed/ archival
    - Planner: adds a row when work is identified; updates Status as it changes; removes the row once the outcome is recorded (a closed triple, or an explicit drop); git history preserves prior state
    - Framework ships a skeleton `ai/task.md`; `bin/propagate.sh` excludes it from overwrite and seeds it only when absent in the target, per `context.md` treatment

[Return to Table of Contents](#table-of-contents)

## P01 Trace

  - P01.1 Traceability Matrix Management
    - Planner: Maintains traceability matrix in ai/workspace/trace/trace-traceability-matrix-master.md
    - Planner: Updates matrix when requirements, designs, code, or tests modified
  - P01.2 Traceability Verification
    - Planner: Verifies bidirectional links exist: requirements ↔ design ↔ code ↔ test (navigable forward and backward)
    - Planner: Identifies and resolves traceability gaps
    - Planner: Generates traceability reports on demand
  - P01.3 Requirements Traceability
    - Planner: Maintains traceability matrix linking requirements through implementation
    - Planner: Updates matrix when designs, code, or tests modified
    - Planner: Ensures orphaned requirements or implementations identified
  - P01.4 Traceability Matrix Structure
    - Planner: Maintains single traceability matrix in ai/workspace/trace/trace-traceability-matrix-master.md
    - Required sections:
      - Functional Requirements: ID, Requirement, Design, Code, Test, Status
      - Non-Functional Requirements: ID, Requirement, Target, Design, Code, Test, Status
      - Component Mapping: Component → Requirements → Design → Source → Test
      - Design Document Cross-Reference: Design Doc → Requirements → Code → Tests
      - Test Coverage: Test File → Requirements Verified → Code Coverage
      - Bidirectional Navigation: Forward (Req→Design→Code→Test) and Backward (Test→Code→Design→Req)
    - Planner: Updates matrix when requirements, designs, code, or tests change

[Return to Table of Contents](#table-of-contents)

## P02 Audit


  - P02.1 Purpose
    - Systematic verification of ongoing governance compliance
    - Detection of protocol drift, documentation gaps, and process deviations
    - Establishment of quality baseline for continuous improvement
  - P02.2 Audit Triggers
    - Milestone-based: Upon completion of major development phases; an occasion for the human to request an ad-hoc audit (P02.10.2), not an automatic audit
    - Human-requested: Ad-hoc audits when compliance concerns arise
    - Baseline: After initial code generation before production deployment; an occasion for the human to request an ad-hoc audit (P02.10.2), not an automatic audit
    - Verification: After implementation of a change that altered source code (P02.10.1)
    - Mode selection: Human-requested audits resolve to one of two modes — strategic (Planner) or tactical (engine audit loop) — per P02.9
  - P02.3 Audit Scope
    - Protocol compliance: All protocols
    - Document compliance: Naming, formatting, cross-linking, version histories
    - Code quality: Thread safety, error handling, documentation standards
    - Naming consistency: Generated code element names match name registry (modules, classes, functions, constants)
    - Traceability: Requirement ↔ design ↔ code ↔ test linkages
    - Configuration management: Code vs. baseline verification
  - P02.4 Audit Procedure
    - P02.4.1 Strategic-led (frontier reasoning)
      - Planner: Conducts systematic review of source code against governance requirements
      - Planner: Documents findings with severity classification (critical, high, medium, low, info)
      - Planner: Provides evidence for each finding (file paths, line numbers, specific violations)
      - Planner: Calculates compliance metrics (percentage, deficiency counts by severity)
    - P02.4.2 Tactical-led (engine audit loop)
      - Planner: Prepares audit-uml.md and audit-index.md in the state directory; obtains human approval
      - Planner: Authors a T03 audit prompt and presents the engine command (P13.3)
      - Engine: Runs a read-only worker/reviewer loop, one audit-index.md item per iteration, accumulating findings in audit-report.md
      - Recipe selection is automatic on presence of audit-index.md in the state directory; operational detail in ai/governance/software-engineering/doc/guide-audit-loop.md
      - Outcome: findings consolidated into the audit report deliverable (P02.5)
  - P02.5 Audit Deliverables
    - Planner: Creates audit report following naming format: audit-<uuid>-<audit name>.md
    - Planner: Stores audit reports in ai/workspace/audit/ folder
    - Audit report template: ai/governance/software-engineering/templates/T08-audit.md (mode field records strategic or tactical)
    - Tactical-led runs: audit-report.md is archived to audit-<uuid>-<name>.md on SHIP automatically (see guide-audit-loop.md §7)
    - Audit report structure:
    - Executive summary with compliance status and critical issue count
    - Protocol-by-protocol compliance assessment
    - Document compliance review
    - Code quality assessment
    - Critical issues section with detailed findings
    - High/medium/low priority issues sections
    - Compliance summary with metrics
    - Recommendations for remediation
    - Positive findings (strengths identification)
  - P02.6 Remediation Process
    - Planner: Converts critical and high-priority audit findings to issue documents via P03
    - Planner: References source code audit report in issue documents
    - Planner: Issue resolution follows standard P03 → P04 → implementation workflow
    - Planner: Tracks remediation progress in audit report updates
    - Planner: Disposes of medium, low and info findings per P02.11
  - P02.7 Audit Trail
    - Planner: Maintains chronological audit history
    - Planner: Links related audits (initial → verification → closure)
    - Planner: Preserves audit reports for process improvement analysis
  - P02.8 Audit Closure
    - P02.8.1 Closure Criteria
      - All critical findings fully resolved
      - All high-priority findings addressed or mitigated with documented acceptance
      - Completion documented in audit report
      - Human approval obtained
    - P02.8.2 Closure Process
      - Planner: Conducts a verification audit (P02.10.1) after remediation completed, when remediation changed source code
      - Human: May waive the verification audit when remediation changed documents only; waiver recorded in the audit report closure block
      - Planner: Verifies all closure criteria satisfied
      - Planner: Documents closure status with final compliance metrics
      - Planner: Records closure date and approver
      - Human: Reviews closure documentation
      - Human: Approves audit closure and authorizes proceeding to next phase
    - P02.8.3 Post-Closure Archival
      - Planner: Moves closed audit report to ai/workspace/audit/closed/
      - Planner: Updates audit traceability links in master traceability matrix
      - Planner: Preserves read-only access for future reference
    - P02.8.4 Reopening Closed Audits
      - Prohibited: Closed audits are immutable
      - New findings: Create new audit with reference to closed audit
      - Verification of remediation: Covered by a new audit (P02.10.1)

  - P02.9 Audit Modes
    - Two audit modes satisfy this protocol; the human selects by trigger phrase (primer §4.1)
    - P02.9.1 Strategic audit
      - Trigger: "conduct a strategic audit"
      - Actor: Planner (frontier reasoning)
      - Method: Reads source via MCP and reasons holistically; authors the audit report directly
      - Best for: architecture, protocol and name-registry conformance, traceability, cross-cutting judgement
      - Bound: Worker/reviewer context budget does not apply; large codebases may exceed a single review pass
    - P02.9.2 Tactical audit
      - Trigger: "conduct a tactical audit"
      - Actor: engine audit loop (local model)
      - Method: Item-by-item per audit-index.md, one per iteration, read-only; findings accumulate in audit-report.md
      - Best for: exhaustive per-function coverage and unattended runtime (--duration)
      - Flag: orchestrator selects audit recipes automatically when audit-index.md is present in the state directory
      - Procedure: ai/governance/software-engineering/doc/guide-audit-loop.md
    - Both modes terminate at audit-<uuid>-<name>.md (T08) and feed remediation via P02.6 (P03)

  - P02.10 Audit Classes
    - The class states the purpose and depth of an audit; it is independent of the mode (P02.9), which states the actor
    - T08 field audit_info.class records the class
    - P02.10.1 Verification audit
      - Purpose: confirm that one change meets its acceptance criteria and introduces no regression
      - Trigger: after implementation of a change that altered source code (P02.8.2)
      - Scope: the change's acceptance criteria and test cases; the mutations the change defines; the full test suite; commit scope against the change's affected components
      - Excluded: exploratory mutations; probes of code the change did not alter
      - Findings: an unmet acceptance criterion; a regression; a defect introduced on lines the change altered
      - Observations: a pre-existing defect noticed in passing is recorded in one line under observations; it is not a finding and creates no work
    - P02.10.2 Ad-hoc audit
      - Purpose: find defects at any depth
      - Trigger: human request only; never automatic
      - Scope: P02.3; exploratory probes and additional mutations permitted
      - Findings: triaged per P02.11

  - P02.11 Triage and Stop Conditions
    - Disposition by severity:
      - Critical: remediated before audit closure (P02.6)
      - High: remediated, or mitigated with documented human acceptance, before audit closure (P02.6, P02.8.1)
      - Medium: remediated before the next release
      - Security-relevant low: treated as medium
      - Other low: recorded in the task register (P00.20) as deferred; remediated when the affected code changes for another reason, or in a release batch
      - Info: recorded in the task register only when an action is recommended
      - Surviving mutation (test gap): info
    - Change stop condition: a change closes when its verification audit reports no unmet acceptance criterion, no regression and no introduced defect of medium severity or higher; an introduced low defect is disposed of per the low rows above
    - Remediation rounds: at most one remediation round per change; findings remaining after that round are recorded in the task register and do not hold the change open

[Return to Table of Contents](#table-of-contents)

## P03 Issue

  - P03.1 Issue creation from test results
    - Planner: Reads template from ai/governance/software-engineering/templates/T06-issue.md
    - Planner: Before specifying any target file_path in a T06 issue, reads the project entry point configuration (pyproject.toml [project.scripts] or equivalent) and confirms the named file is in the deployment path
    - Planner: Creates issue documents from errors reported in ai/workspace/test/result using T06 template and saves them in folder ai/workspace/issues
  - P03.2 Reserved for future use
    - Planner: Reserved for future use
  - P03.3 Debug workflow
    - Worker: Debugs issues submitted from the loop and returns change proposal to planner
  - P03.4 Issue updates
    - Planner: Reads template from ai/governance/software-engineering/templates/T06-issue.md
    - Planner: Updates issue documents from bugs using T06 template and saves them in folder ai/workspace/issues
  - P03.5 Non-Conformance Reporting
    - Planner: Documents instances where generated code deviates from design specifications
    - Planner: Records deviation type, severity, affected components
    - Planner: Tracks non-conformance trends for process improvement
  - P03.6 Post-Implementation Review
    - Planner: Evaluates code generation effectiveness after issue resolution
    - Planner: Documents lessons learned
    - Planner: Provides protocol improvement recommendations for human review (protocols immutable, human-modified only)
  - P03.7 Issue-Change Coupling
    - Planner: Updates issue document with change_ref field (UUID) when change created
    - Planner: Sets issue status to "resolved" when corresponding change status becomes "implemented"
    - Planner: Verifies bidirectional linkage exists: issue.change_ref ↔ change.source.reference
    - Planner: Prevents issue closure without corresponding change document for source code issues
    - Planner: issue.iteration must equal change.iteration throughout cycle
    - Planner: When debugging requires new iteration, both documents increment together
    - Planner: Git commit captures synchronized iteration state
    - Planner: Validates iteration match before proceeding
    - Note: One-to-one coupling does not prevent modification of paired issue/change documents during debugging iterations

[Return to Table of Contents](#table-of-contents)

## P04 Change

  - P04.1 Change document creation
    - Planner: Reads template from ai/governance/software-engineering/templates/T07-change.md
    - Planner: Creates change documents exclusively from issue documents using T07 template and saves them in folder ai/workspace/change
    - Planner: For human-requested source code changes, first creates issue document via P03, then creates change document referencing that issue
    - Planner: For enhancement or requirement change requests, creates issue document via P03 with type `enhancement` or `requirement_change` and origin `requirement_change`, then creates change document referencing that issue
    - Exception: Non-source-code changes (ai/workspace/ documents per 1.4.10) may be implemented directly after human approval without issue/change documents
    - Exception: Initial implementation of source code from an approved design document does not require issue or change documents. The forward path is: approved design → T03 prompt → worker/reviewer execution → review. Issue and change documents are required only when execution fails (engine BLOCKED) or tests fail.
    - Cross-reference: P13.2 — T03 prompt_info.source_ref distinguishes design-sourced prompts (this exception) from change-sourced prompts; coupled_docs is required only for the latter.
  - P04.2 Document coupling
    - Planner: Ensures one-to-one coupling between issue and change documents
    - Planner: Every source code change document must reference exactly one source issue document via UUID
    - Planner: Every resolved source code issue must reference exactly one change document via UUID
    - Planner: Prohibits multiple change documents addressing same issue or multiple issues addressed by same change
    - Planner: Change references source issue UUID in coupled_docs.issue_ref field
    - Planner: Change iteration number matches source issue iteration number at creation
    - Planner: When issue iteration increments, corresponding change iteration increments synchronously
    - Planner: Verifies iteration synchronization before workflow transitions
  - P04.3 Design document updates
    - Planner: Updates all relevant design documents after implementation
  - P04.4 Design document cross-linking
    - Planner: Insures all design document updates contain change references and links to their source change document
  - P04.5 Change Review
    - Planner: Performs impact analysis before change approval
    - Planner: Evaluates effects on dependent components, interfaces, data structures
    - Planner: Documents impact analysis results in change document
  - P04.6 Requirements Change Management
    - Planner: Links requirement changes to affected design elements
    - Planner: Performs impact analysis when requirements change
    - Planner: Updates requirement traceability matrix after changes
  - P04.7 Maintenance Classification
    - Planner: Categorizes changes: corrective, adaptive, perfective, preventive
    - Planner: Records classification in change document metadata
    - Planner: Tracks change type distribution for process metrics
  - P04.8 Checkpoint Strategy
    - Worker: Creates automatic checkpoint per file modification during code generation
    - Worker: Checkpoint captures pre-modification state for rewind capability
    - Worker: Failed verifications trigger rewind to checkpoint before modification
    - Planner: Reviews checkpoint log after code generation completion
    - Git commit occurs at iteration boundaries after human approval
    - Checkpoint scope: Session-local, ephemeral
    - Human oversight: Maintained through iteration approval gates
    - Rollback efficiency: Eliminates manual file restoration during debug cycles
  - P04.9 Change Impact Analysis
    - Planner: Evaluates change effects on system integrity, performance, security
    - Planner: Identifies all components requiring modification
    - Planner: Documents cascading effects in change document
  - P04.10 Maintenance Documentation
    - Planner: Updates all affected documentation when changes implemented
    - Planner: Maintains documentation currency with code state
    - Planner: Cross-links updated documents to source change document
  - P04.11 Documentation domain
    - Change documentation is only required for source code changes in src/. Change documentation to documents in the ai/workspace/ is not required and can be made directly after human approval.
  - P04.12 Trivial Change Exemption
    - Definitions:
      - Trivial: the outcome is fully predictable before implementation; no analysis, experimentation, or design judgement is required to determine the correct solution.
      - Surgical: confined to a single, well-bounded location in the codebase; does not disturb surrounding logic, interfaces, or dependent components.
    - A qualifying change must be both trivial and surgical simultaneously. Either quality alone is insufficient.
    - When all five criteria below are satisfied, planner may implement directly after human approval — no T06, T07, T03, or engine required. Git commit history is the sole audit record for exempt changes.
    - Criteria (all must hold simultaneously):
      - (1) Confined to a single function or entry point
      - (2) Net line delta ≤20 lines
      - (3) No interface changes (signatures, contracts, public APIs)
      - (4) Unambiguous with no design decisions required
      - (5) Human approval obtained before implementation
    - If any criterion fails, standard T06 → T07 → T03 → engine workflow applies.

[Return to Table of Contents](#table-of-contents)

## P10 Project Initialization (Execute once)

  - P10.1 Project folders
    - Create (see P10.6 Project folder structure)
  - P10.2 GitHub documents
    - Create .gitignore in project root:
    - Offer to keep the ai/ framework out of a fork's GitHub history entirely.
```
# Python
__pycache__/
*.pyc
.pytest_cache/
dist/
build/
*.egg-info/

# Virtual environments
venv/
.venv/

# Distribution / packaging
dist/
build/
*.egg-info/

# MacOS
.DS_Store
**/.DS_Store
.zsh_history

# Logs
*.log
**/*.log

# Obsidian
.obsidian/
*.canvas

# AI framework (consolidated under ai/)
# Owned-project (tracked) mode below: the framework lives in ai/ and is
# version-controlled; only transient state and generated output are ignored.
# Third-party fork (isolation) mode: replace this section with two lines —
#   /ai/
#   /CLAUDE.md
# — to keep the framework out of the fork's history entirely.
# else
deprecated/
ai/workspace/report/
ai/workspace/ai/
ai/state/
ai/dashboard-alerts.md
ai/chat/sessions/
ai-local/

# Worker and Reviewer
CLAUDE.local.md
.claude/settings.local.json
.claude/commands/

# other
10000
test.txt
**/tmp
*.pdf

```

  - P10.3 README
    - Create initial skeleton 'README.md' document in each folder
  - P10.4 Initialize downstream project
    - Human: Run `bin/propagate.sh <project-root>` from the framework repository root to push `ai/` into the downstream project directory
    - Human: Rename the target directory to `<project name>` if not already named
    - No recipe path configuration required. Orchestrator resolves recipes relative to its own location.
  - P10.5 Traceability Matrix
     - Create skeleton trace-traceability-matrix-master.md in ai/workspace/trace/
  - P10.6 Project folder structure
    - ai/ holds framework files plus only the project files declared in the layout below (config.yaml, context.md, task.md, approvals.yaml, state/, logs/, dashboard-alerts.md, chat/, workspace/)
    - Framework-owned folders: ai/engine/, ai/core/, ai/webui/, ai/governance/<model>/, ai/profiles/; propagation replaces their contents. All other ai/ content is project-owned (proposal-5bcd46ad)
    - A project in the pre-5bcd46ad layout (ai/ael/, ai/governance.md) is migrated once with bin/migrate-layout.sh before propagation
    - Any other project file belongs outside ai/; bin/propagate.sh relocates such files, and retired framework files, to ai-local/ and logs them in ai-local/RELOCATED.md
    - bin/propagate.sh never deletes a file; a locally edited framework file is copied to ai-local/ before it is overwritten; the human deletes relocated files after review
    - Layout
```
    └── <project name>/
        ├── ai/                       # Framework — operational rules + execution space
        │   ├── engine/               # Framework-owned: orchestrator, recipes, engine-mcp
        │   ├── governance/
        │   │   └── software-engineering/  # Framework-owned: governance model (this document, templates)
        │   ├── profiles/             # Framework-owned: model profiles
        │   ├── core/                 # Framework-owned: code shared by engine and web GUI
        │   ├── webui/                # Framework-owned: web GUI (ai/webui/start) and Overwatch
        │   ├── config.yaml           # Engine configuration (project-owned, git-tracked)
        │   ├── context.md            # engine profile only — worker/reviewer context (team shared)
        │   ├── task.md                # open-work register (git-tracked)
        │   ├── approvals.yaml        # operator approvals, written and committed by ai/engine/src/approve.py (git-tracked)
        │   ├── state/                # engine loop state (ephemeral, excluded from git)
        │   ├── logs/                 # engine run-log archive (log_archive_dir)
        │   ├── dashboard-alerts.md   # overwatch output (excluded from git)
        │   ├── chat/                 # web GUI planner chat: profiles.yaml (git-tracked), sessions/ (excluded from git); never changed by propagation
        │   └── workspace/            # Framework execution space
        │       ├── report/            # Reports (excluded from git)
        │       │   └── closed/
        │       ├── requirements/
        │       │   └── closed/
        │       ├── design/
        │       ├── change/
        │       │   └── closed/
        │       ├── issues/
        │       │   └── closed/
        │       ├── proposal/
        │       │   └── closed/
        │       ├── prompt/
        │       │   └── closed/
        │       ├── trace/
        │       ├── audit/
        │       │   └── closed/
        │       ├── test/
        │       │   ├── closed/
        │       │   └── result/
        │       │       └── closed/
        ├── ai-local/                 # Project files relocated from ai/ by propagation (see RELOCATED.md; excluded from git)
        ├── .claude/                  # Claude Code profiles only; most contents git-tracked (see P10.2 excludes)
        │   ├── settings.json         # Team-shared, git-tracked
        │   ├── hooks/                # Hook scripts (e.g. run-tests.sh), git-tracked
        │   └── validation/           # Skill docs provisioned from ai/governance/software-engineering/skills/, git-tracked
        ├── CLAUDE.md                 # Claude Code profiles only (team shared)
        ├── CLAUDE.local.md           # Claude Code profiles only (excluded from git)
        ├── venv/                     # Python virtual environment (excluded from git)
        ├── dist/                     # Python build artefacts (excluded from git)
        ├── docs/                     # Technical Documents
        ├── bin/                      # Project-scoped integration scripts
        ├── tests/                    # Test files (root level)
        ├── src/                      # Source code
        └── deprecated/               # Archive (excluded from git)
```

  - P10.7 Python Virtual Environment Setup (Human executes)
    - Human: virtual environment setup instructions for when project initialization completes
```
# Create virtual environment in project root
cd <project name>

python3 -m venv venv

# Activate virtual environment
source venv/bin/activate

# Install project dependencies
pip install -e .[dev]

# Verify installation
pip list
```
  - P10.8 Implementation Profile Setup (Human executes)
    - Human: Select implementation profile from ai/profiles/
    - Human: Create worker/reviewer context file at project root per selected profile
    - **Claude profile** (Worker and reviewer = Claude Code):
      - Install Claude Code: `npm install -g @anthropic-ai/claude-code`
      - Ensure Anthropic API key is configured
      - Create `CLAUDE.md` at project root with project context
      - Create `.claude/` directory structure per P10.6
      - Provision mandatory skill: follow ai/governance/software-engineering/skills/validation/run-tests.md §2.0 to install `.claude/hooks/run-tests.sh` and merge its PostToolUse block into `.claude/settings.json` (P00.18)
      - Reference: [claude-code.md](../../profiles/claude-code.md)
    - **claude-omlx profile** (Worker and reviewer = Claude Code CLI → oMLX → Devstral):
      - Ensure oMLX is running on `http://127.0.0.1:8000` with Devstral loaded
      - Install Claude Code: `npm install -g @anthropic-ai/claude-code`
      - No Anthropic API key required
      - Create `CLAUDE.md` at project root with project context
      - Create `.claude/` directory structure per P10.6
      - Provision mandatory skill: follow ai/governance/software-engineering/skills/validation/run-tests.md §2.0 to install `.claude/hooks/run-tests.sh` and merge its PostToolUse block into `.claude/settings.json` (P00.18)
      - Reference: [claude-omlx.md](../../profiles/claude-omlx.md)
    - **engine-mcp setup (Claude Desktop profile, optional)**:
      - Server: `ai/engine/mcp/server.py` in the AI-G&O clone (versioned with the engine; replaces the separate ael-mcp repository)
      - Interpreter: the engine's Python environment (dependencies from `ai/engine/requirements.txt`); the server launches the orchestrator with the same interpreter
      - Add to `~/Library/Application Support/Claude/claude_desktop_config.json`:
```json
{
  "mcpServers": {
    "engine-mcp": {
      "command": "/path/to/engine-venv/bin/python",
      "args": ["/path/to/AI-Governance-and-Orchestration/ai/engine/mcp/server.py"]
    }
  }
}
```
      - Replace both paths with the engine environment's interpreter and the local clone path
      - Restart Claude Desktop to load the new MCP server
      - Reference: P00.11
    - **Engine setup (both profiles)**:
      - Install engine dependencies: `pip install -r ai/engine/requirements.txt`
      - Configure `ai/config.yaml` with inference endpoint and MCP server definitions
      - `ai/engine/src/orchestrator.py` resolves context-window size at startup (config.yaml override → live oMLX query → per-model config.yaml override → unknown) and writes context-budget.md to the state directory automatically; no separate script to run
      - Recipe location: `<project name>/ai/engine/recipes/` (loop) and `<project name>/ai/governance/software-engineering/recipes/` (audit); run types are declared in `ai/governance/software-engineering/manifest.yaml`
      - Reference: P00.11, P10.4

  - P10.9 Python documents
    - Create pyproject.toml in project root:
```
[project]
name = "\<project-name\>"
version = "0.1.0"
description = "<project description>"
authors = [{name = "<author name>"}]
license = {text = "MIT"}
requires-python = ">=3.9"
dependencies = [
]

[project.optional-dependencies]
dev = [
    "pytest>=7.0.0",
    "pytest-asyncio>=0.21.0",
    "pytest-cov>=4.0.0",
]

[build-system]
requires = ["setuptools>=61.0"]
build-backend = "setuptools.build_meta"

[tool.pytest.ini_options]
asyncio_mode = "auto"
testpaths = ["tests"]
python_files = ["test_*.py"]
python_classes = ["Test*"]
python_functions = ["test_*"]

[tool.coverage.run]
source = ["src"]
omit = ["*/tests/*"]

[tool.coverage.report]
exclude_lines = [
    "pragma: no cover",
    "def __repr__",
    "raise AssertionError",
    "raise NotImplementedError",
]
```

[Return to Table of Contents](#table-of-contents)

## P11 Requirements

  - P11.1 Purpose
    - Systematic requirements capture and validation before design
    - Establishes baseline for design decomposition and traceability
  - P11.2 Requirements Capture
    - Planner: Reads template from ai/governance/software-engineering/templates/T01-requirements.md
    - Planner: Assists human through requirements elicitation
    - Planner: Prompts for functional, non-functional, architectural requirements
    - Planner: Validates completeness, clarity, testability
    - Planner: Identifies conflicts and dependencies
    - Planner: Creates requirements-<project>-master.md using T01 template
    - Planner: Saves in ai/workspace/requirements/
  - P11.3 Requirements Validation
    - Planner: Verifies each requirement has objective acceptance criteria
    - Planner: Ensures requirements are testable and unambiguous
    - Planner: Documents validation results in validation section
    - Human: Reviews and approves requirements baseline
  - P11.4 Requirements Baseline
    - Human: Approves requirements document
    - Planner: Establishes baseline for design phase
    - Planner: Initializes traceability matrix with requirements
  - P11.5 Requirements Lifecycle
    - Active: ai/workspace/requirements/requirements-<project>-master.md
    - Closed: ai/workspace/requirements/closed/ after human acceptance
    - Reopening: Move from closed/ to active, proceed with change workflow
    - No iteration numbering - git history tracks all changes
  - P11.6 Requirements Change Management
    - Changes trigger P04 Change workflow
    - Planner: Performs impact analysis across design/code/test
    - Planner: Updates traceability matrix
    - Human: Approves changes
  - P11.7 Reserved for future use

[Return to Table of Contents](#table-of-contents)
## P12 Design

  - P12.1 Tier 1: System Architecture
    - Planner: Reads template from ai/governance/software-engineering/templates/T02-design.md
    - Planner: Creates design-\<project\>-master.md from human requirements using T02 template
    - Planner: Defines system architecture, technology stack, cross-cutting concerns
    - Planner: Includes system-level Mermaid diagrams (architecture, component interaction, state machine, data flow)
    - Planner: Clearly designates document as master design within document content
    - Planner: Initialises design-\<project\>-name_registry-master.md; populates package name, top-level module names, and Mermaid class diagram skeleton
  - P12.2 Tier 1 Review
    - Planner: Presents master design document for human approval
    - Planner: Documents review findings, required changes, approval decision
    - Planner: Proceeds with Tier 2 decomposition only after approval recorded
  - P12.3 Tier 2: Domain Decomposition
    - Planner: Reads template from ai/governance/software-engineering/templates/T02-design.md
    - Planner: Decomposes master into functional domains using T02 template
    - Planner: Creates design-\<uuid\>-domain_\<name\>.md for each domain
    - Planner: Each domain defines: boundaries, interfaces, domain patterns, responsibilities
    - Planner: Includes domain-level Mermaid diagrams as needed
    - Planner: Extends name registry with domain-level module names and key class names per domain
  - P12.4 Tier 2 Review
    - Planner: Presents domain design documents for human approval
    - Planner: Documents review findings, required changes, approval decision
    - Planner: Proceeds with Tier 3 decomposition only after approval recorded
  - P12.5 Tier 3: Component Decomposition
    - Planner: Reads template from ai/governance/software-engineering/templates/T02-design.md
    - Planner: Decomposes each domain into components using T02 template
    - Planner: Creates design-\<uuid\>-component_\<domain\>_\<name\>.md for each component
    - Planner: Each component defines: implementation details, interfaces, processing logic, error handling
    - Planner: Includes component-level Mermaid diagrams as needed
    - Planner: Finalises name registry with all functions, constants, and complete signatures; registry is canonical before T03 creation
  - P12.6 Tier 3 Review
    - Planner: Presents component design documents for human approval
    - Planner: Documents review findings, required changes, approval decision
    - Planner: Proceeds with T03 prompt creation only after approval recorded
  - P12.7 Design Hierarchy Naming Convention
    - Tier 1: design-\<project\>-master.md (single master document)
    - Tier 2: design-\<uuid\>-domain_\<name\>.md (one per domain)
    - Tier 3: design-\<uuid\>-component_\<domain\>_\<name\>.md
    - Registry: design-\<project\>-name_registry-master.md (singleton, maintained across all tiers)
  - P12.8 Exploration Phase
    - Worker: Supports exploratory code generation without formal design hierarchy
    - Use case: Proof-of-concept development, technology validation, prototype iteration
    - Documentation: Lightweight T03 prompts without coupled design documents
    - Permission scope: Limited to experimental/ directory tree
    - Testing: Informal validation, no formal test documentation required
    - Transition: Successful prototypes promote to formal design workflow
    - Human decision: Determines when exploration transitions to formal development
    - Audit exemption: Exploration work excluded from P02 compliance audits
    - Git workflow: Feature branches for exploration, merge on formalization
  - P12.9 Cross-Linking Requirements
    - Planner: Master lists all Tier 2 domain document references
    - Planner: Each domain lists: master parent reference, all Tier 3 component children references
    - Planner: Each component lists: domain parent reference, generated code file paths
    - Planner: Uses Markdown links with GitHub heading anchors for all cross-references: `[Text](file.md#heading-anchor)`, or `[Text](#heading-anchor)` within a document
      - Anchor: heading text in lowercase; punctuation removed; each space replaced by a hyphen; a repeated heading takes the suffix -1, -2, ...
      - Angle brackets are used only around a path that contains spaces
  - P12.10 Context Window Constraints
    - Planner: Ensures design documents at each tier do not exceed worker/reviewer context window
    - Planner: T03 prompts embed only Tier 3 component designs relevant to code generation task
  - P12.11 Design Verification
    - Planner: Validates design completeness at each tier before proceeding to next tier
    - Planner: Verifies all functional requirements have corresponding design coverage
    - Planner: Confirms all non-functional requirements addressed across design hierarchy
  - P12.12 Requirements Traceability
    - Planner: Assigns unique identifier to each functional and non-functional requirement
    - Planner: Maps requirements through design tiers: requirement → master → domain → component
    - Planner: Maintains bidirectional links in traceability matrix
  - P12.13 Requirements Validation
    - Planner: Verifies design hierarchy satisfies all stated requirements before baseline
    - Planner: Documents validation results in master design document
    - Planner: Resolves discrepancies before proceeding to code generation
  - P12.14 Document Storage
    - Planner: Saves all design documents in ai/workspace/design
  - P12.15 Visual Documentation Requirements
    - Planner: Embeds Mermaid diagrams directly within design documents at all tiers
    - Tier 1 Master: System architecture, overall component relationships, system-level state machines
    - Tier 2 Domain: Domain boundaries, domain internal structure, domain interfaces
    - Tier 3 Component: Component-specific flows, detailed state machines, data transformations
    - Planner: All diagrams use Mermaid syntax within markdown code blocks
    - Planner: Each diagram includes: purpose statement, legend, cross-references
    - Planner: Updates diagrams when design modifications require visual clarification
    - Planner: Maintains diagram consistency with textual design specifications
  - P12.16 Name Registry
    - Planner: Creates design-\<project\>-name_registry-master.md at Tier 1 design phase
    - Planner: Stores registry in ai/workspace/design/
    - Registry document contains two sections:
      - Mermaid class diagram: visual representation of all program elements and relationships (human comprehension)
      - YAML element table: machine-readable canonical name list (T03 prompt inclusion)
    - YAML element table structure:
      - naming_conventions: package naming rules, module casing, class casing, function casing, constant casing
      - packages: name, path
      - modules: name, import_path, package
      - classes: name, module, base_classes
      - functions: name, module, signature
      - constants: name, module, type
    - Planner: Populates incrementally — packages and modules at Tier 1, class names at Tier 2, functions and constants with full signatures at Tier 3
    - Planner: Registry must be complete and approved before first T03 prompt creation
    - Planner: Updates registry when design changes affect named elements
    - Planner: Cross-links registry document to all design documents that define its elements

[Return to Table of Contents](#table-of-contents)

## P13 Prompt

  - P13.1 Purpose
    - Manage creation and lifecycle of T03 prompt documents
    - Facilitate planner → worker/reviewer code generation communication
  - P13.2 Prompt Creation
    - Prompt documents are always worker/reviewer specific; prompt_info.target_profile declares which profile (engine, claude_code, claude_omlx, or mistral_vibe) a given prompt targets; the legacy value ael in closed documents is read as engine.
    - Planner: Reads template from ai/governance/software-engineering/templates/T03-prompt.md
    - Planner: Creates prompt documents from design documents (initial implementation, P04.1 exception) or from change documents (corrective/enhancement cycle) using T03 template
    - Planner: Saves prompts with naming format prompt-<uuid>-<name>.md in ai/workspace/prompt/
    - Planner: UUID assignment follows workflow initiation pattern:
    - First document created in workflow (Issue OR Change) generates new 8-character UUID
    - All subsequently coupled documents (Change, Prompt, Test, Result) inherit that UUID
    - UUID propagates through entire document lifecycle maintaining referential integrity
    - Planner: Rewrites prompt documents in place when revisions required
    - Planner: Embeds complete design specifications and schema within prompt documents
    - Planner: Ensures prompt documents are self-contained requiring no external file references
    - Planner: The following tactical_brief and context-budget directives apply only when prompt_info.target_profile is engine; tactical_brief is not consumed by claude_code, claude_omlx or mistral_vibe profiles and may be omitted for those
    - Planner: Populates tactical_brief field with a concise prose engine task payload (~200-400 tokens); brief contains only: file(s) to modify, hard constraints, implementation steps, deliverable path(s), success criteria; all governance metadata omitted from brief
    - Planner: Calls omlx_model_status (mcp_omlx) for the configured model before authoring tactical_brief; a null or missing settings.max_context_window is treated as unresolved and the operator is warned, consistent with the resolver's own unknown-window handling
    - Planner: Reads context-budget.md (written automatically by the orchestrator at engine runtime) and adjusts brief size to fit within available context headroom
    - Planner: Verifies tactical_brief field is non-empty before issuing engine command; an empty or placeholder brief causes orchestrator fallback to full raw document, inflating context and risking saturation
    - Planner: Ensures tactical_brief is authored in a ```yaml fenced block with tactical_brief as the root key; the orchestrator scans only ```yaml blocks — plain text or non-YAML fenced blocks are not detected and cause fallback to raw document; when using per-section YAML blocks, §8.0 must be a dedicated ```yaml block (not ```text) with tactical_brief: as the sole root key
    - Planner: config.yaml `loop.max_iterations` controls the number of outer loop cycles (worker + reviewer pass pairs); `loop.phase_max_iterations` controls the number of inner tool-call iterations per phase; these are distinct values and must not be conflated in T03 prompt notes
    - Planner: engine end is logged as `INFO engine end rc=N` in the .LOG file on all exits including unexpected termination; absence of this line in a log indicates unclean exit (signal, crash, or resource failure); log review should check for this line before concluding outcome
    - Planner: Before specifying any target file path in a T03 prompt, reads the project entry point configuration (pyproject.toml [project.scripts] or equivalent) and confirms the named file is in the deployment path
    - Planner: Embeds element_registry field in T03 prompt from name registry master, scoped to elements relevant to the code generation task
    - Planner: When source_ref references a change document (change-<uuid>), prompt references that change's UUID in coupled_docs.change_ref field, prompt iteration number matches source change iteration number, and synchronization is maintained through debug cycles; verifies coupling before prompt creation
    - Planner: When source_ref references a design document (design-<uuid>, initial implementation per P04.1), coupled_docs is omitted; no change document exists to couple to
    - GitHub version control maintains complete revision history
  - P13.3 Human Handoff
    - Planner: Verifies worker/reviewer context file exists at project root before providing command
    - Planner: If context file absent, generates initial context file with project context
    - Planner: Generated context file requires human approval before proceeding
    - Context file name: Defined in implementation profile (ai/profiles/)
    - Human: Records each approval of a tracked work item with `python ai/engine/src/approve.py <uuid> <stage>` (SE: change and prompt); the command commits ai/approvals.yaml and binds the approval to the current content of the stage's documents
    - Human: Re-approves after any edit of an approved document, or after a document with the same UUID is added (for example a prompt revised after BLOCKED); otherwise the engine refuses the run (exit 3)
    - Planner: Passes the approved prompt itself as the engine task, from `ai/workspace/prompt/`; the engine and engine-mcp refuse any other task file for a tracked work item
    - Planner: After human approval of T03 prompt, presents worker/reviewer execution options; human selects preferred option:

    - **Option A — Human executes (all profiles):**
      - Planner: Provides ready-to-execute engine command in conversation
      - Human: Executes command from project root directory
      - Engine exits with SHIP (proceed to review) or BLOCKED (create T06 Issue)
      - Human: Notifies planner of engine outcome
      - Example command:

```bash
python ai/engine/src/orchestrator.py --mode loop \
  --task ai/workspace/prompt/prompt-<uuid>-<n>.md
```

    - **Option B — planner launches via engine-mcp (Claude Desktop profile only):**
      - Human: Chooses to delegate engine launch to planner
      - Planner: Calls `start_engine` with `project_dir` and T03 prompt path as `task` parameter
      - Engine runs detached; planner returns `run_id`, PID, and log path
      - Human: Requests status check when ready
      - Planner: Calls `engine_status`; reports SHIP or BLOCKED outcome
      - On BLOCKED: Planner reads `BLOCKED.md` and creates T06 Issue per P03

    - **Option C — Claude Code manual invocation (claude_code/claude_omlx profiles):**
      - Human: Opens Claude Code in the project root
      - Human: Issues the invocation instruction, substituting the T03 prompt path
      - Reference: ai/profiles/claude-code.md §5.0 for full procedure
      - Example instruction:


```text
Implement ai/workspace/prompt/prompt-<uuid>-<name>.md and close the prompt T-Doc
when finished. Leave the issue and change T-Docs active pending test results.
Then, once finished, write a report of what you have done in
ai/workspace/report/report-<uuid>-<name>.md.
```

  - P13.4 Wildcard Permissions
    - Worker: Supports wildcard patterns in permission grants for batch operations
    - Permission scope: src/**/*.py enables modifications across source tree
    - Validation: PreToolUse hooks verify modifications within approved scope
    - Audit trail: All wildcard-permitted modifications logged per-file
    - Human approval: Wildcard grants require explicit approval in T03 prompt
    - Rollback capability: Checkpoint system preserves state before each modification
    - Use cases: Refactoring, formatting, batch updates, code migrations
    - Constraints: Wildcard permissions limited to src/ directory tree
    - Exclusions: Configuration files, test fixtures require individual approval
  - P13.5 Prompt Revision
    - Planner: Rewrites existing prompt documents when changes needed
    - Planner: Documents revision rationale in prompt version_history section
    - GitHub commits provide complete change tracking and rollback capability

[Return to Table of Contents](#table-of-contents)

## P14 Quality

  - P14.1 Purpose
  - P14.2 Code Validation
    - Planner: Verifies generated code implements all design requirements
    - Planner: Validates against design specifications, interface contracts, data schemas
    - Planner: Documents validation results, discrepancies found
  - P14.3 Automated Audits
    - Worker: Stop hook triggers automated compliance audit after code generation
    - Audit verification: Protocol compliance, naming conventions, traceability links
    - Compliance report: Generated in session metadata for planner review
    - Critical violations: Halt workflow, require human intervention before commit
    - Minor violations: Logged as warnings, accumulated for periodic review
    - Audit scope: Document coupling integrity, iteration synchronization, file organization
    - Human review: Planner evaluates audit findings before approving iteration
    - Audit integration: Complements P02 milestone audits with continuous checking
  - P14.7 Hook-Based Auditing
    - Worker: Lifecycle hooks enable automated audit event capture
    - PreToolUse hook: Records design context, requirements traceability before generation
    - PostToolUse hook: Captures test results, validation outcomes after modification
    - Stop hook: Logs session metrics, checkpoint usage, validation summary
    - Audit trail: Stored in session metadata for post-execution review
    - Hook configuration: Defined in <skills_dir>/audit/
    - Automated compliance: Reduces manual audit overhead for repetitive checks
    - Human review: Session metadata reviewed by planner after completion
    - Audit scope: File-level modifications, iteration-level decisions, session-level metrics
    - Integration: Audit events linked to git commits via timestamp correlation

[Return to Table of Contents](#table-of-contents)

## P15 Test

  - P15.1 Purpose
  - P15.2 Test documentation
    - Planner: Reads template from ai/governance/software-engineering/templates/T04-test.md
    - Planner: Creates test documents from source code generated by worker and reviewer using T04 template and saves them in folder ai/workspace/test
  - P15.3 Test Script Creation
    - Test location: tests/ directory at project root (not src/tests/)
    - Planner: Automatic precursor to test execution
    - Planner: Generates executable test scripts from T04 test documentation in tests/
    - Planner: May organise tests by component in subdirectories (tests/\<component\>/); a flat tests/ is equally valid
    - Planner: Uses pytest or unittest framework per pyproject.toml configuration
    - Planner: Names test files with test_*.py convention, after the behaviour under test, not after a document UUID
    - Planner: Records the issue and change UUIDs a test module covers in its module docstring
    - Planner: Links test scripts to test documentation via T04 references
    - Workflow: T04 test doc creation → pytest file generation → test execution
  - P15.4 Test Planning
    - Planner: Creates comprehensive test strategy before code generation
    - Planner: Defines test scope, approach, resources, schedule
    - Planner: Identifies test types: unit, integration, system, acceptance
  - P15.5 Test Case Specification
    - Planner: Structures test cases: preconditions, inputs, expected outputs, postconditions
    - Planner: Links test cases to requirements and design elements
    - Planner: Includes positive, negative, boundary, edge cases
  - P15.6 Test Results Documentation
    - Planner: Records test execution results in standardized format
    - Planner: Captures: pass/fail status, defects found, coverage achieved
    - Planner: Links failed tests to issue documents
  - P15.7 Test Organization
    - Planner: Maintains tests/ as the permanent regression suite; every file under tests/ is permanent
    - Planner: Does not place ephemeral validation or diagnostic scripts in tests/; one-off diagnostics run outside the repository (for example a temporary directory on the target platform) and are not committed
    - Planner: May organise tests by component in subdirectories (P15.3)
  - P15.8 Test Isolation
    - Planner: Uses temporary environments (tempfile, shutil) for test execution
    - Planner: Ensures tests create/destroy controlled test environments
    - Planner: Prevents test pollution through environment isolation
    - Planner: Enables parallel test execution through isolation
  - P15.9 Dependency Mocking
    - Planner: Uses unittest.mock to isolate component dependencies
    - Planner: Mocks external services, file systems, network calls
    - Planner: Verifies interface contracts without external dependencies
    - Planner: Documents mocking strategy in test documentation
  - P15.10 Regression Testing
    - Planner: Validates a specific fix with the permanent test written for it, run alone by node id or -k
    - Planner: Implements progressive validation: minimal → integration → full suite
    - Planner: References the fix's issue and change UUIDs in the test module docstring (P15.3)
  - P15.11 Test Lifecycle Management
    - Test files under tests/ are permanent; they are never moved to a closed/ folder, and git history preserves prior versions
    - Planner: Closes a T04 test document only after the full suite passes; its notes field records the pytest path(s) and the commit that holds them
    - After its T04 closes, a test file is changed or removed only under a new P03 issue and P04 change; the closed T04 is not edited
  - P15.12 Test-Prompt Coupling
    - Test references source prompt UUID in coupled_docs.prompt_ref field
    - Test iteration number matches source prompt iteration number
    - Iteration synchronization maintained through debug cycles
    - Planner verifies coupling before test execution
  - P15.13 Test Result Lifecycle
    - Results named: result-<uuid>-<n>.md in ai/workspace/test/result/
    - Result references parent test UUID in coupled_docs.test_ref field
    - Result iteration matches parent test iteration
    - Failed results trigger issue creation (new UUID assigned)
    - Passed results enable document closure workflow
    - Result documents moved to ai/workspace/test/result/closed/ upon acceptance
  - P15.14 Distribution Creation (Human executes)
    - Human: Distribution build when code generation complete and tests pass
```
cd <project name>

# Clean previous build artifacts:
rm -rf dist/ build/ *.egg-info/

# Build distribution
python -m build

# Verify build artifacts
ls -lh dist/

# Test installation in clean environment
pip install dist/*.whl
```
  - P15.15 Progressive Validation Strategy
    - Planner: Implements graduated validation during debug cycles
    - Targeted validation: Execute minimal test to verify specific fix
    - Integration validation: Execute tests for dependent components
    - Regression validation: Execute full test suite before closure
    - Targeted tests: Written as permanent tests under tests/ and run alone by node id or -k
    - Permanent tests: The whole of tests/ forms the regression suite
    - Diagnostic scripts: Run outside the repository and are not committed
    - Validation sequence mandatory before document closure
    - **Validation Hooks (Worker and reviewer, claude_code/claude_omlx profiles — mandatory):**
      - PreToolUse hook: Validates design constraints before code generation
      - PostToolUse hook: Executes targeted tests after file modification
      - Hook failures trigger checkpoint rewind automatically
      - Design validation: Verifies requirements traceability, architecture compliance
      - Code validation: Executes pytest for modified component; canonical template ai/governance/software-engineering/skills/validation/run-tests.md (P00.18)
      - Hook configuration: Provisioned from ai/governance/software-engineering/skills/validation/ into .claude/hooks/ and .claude/settings.json per P10.8
      - Hook scope: File-level (per modification) and iteration-level (batch)
      - Validation logs: Captured in session metadata for audit trail
  - P15.16 Test Type Selection
    - Unit tests: All component implementations (mandatory)
    - Integration tests: Component boundary interactions (as needed)
    - System tests: Full application deployment (pre-release)
    - Acceptance tests: Requirement validation (milestone-based)
    - Regression tests: All unit/integration tests (permanent)
    - Performance tests: NFR validation (periodic benchmarking)
    - Planner: Selects appropriate test type based on requirements and architecture
    - Test documentation specifies type in test_info.type field
  - P15.17 Test Execution Platforms
    - Unit tests: Development platform with comprehensive mocking
    - Integration tests: Target deployment platform with actual subsystems
    - System tests: Target deployment platform exclusively
    - Acceptance tests: Target deployment platform with stakeholder validation
    - Regression tests: Development platform (primary), target platform (validation)
    - Performance tests: Target deployment platform for accurate measurements
    - Mocking requirements:
      - Development platform: Mock all external dependencies and system services
      - Target platform: Use actual system services where integration testing required
    - Validation workflow:
      - All code changes: Unit tests on development platform
      - Pre-release: Full test suite on target deployment platform
      - Performance benchmarks: Target deployment platform measurements only
    - Platform specification:
      - Define specific development and target platforms in project design documents
      - Document platform-specific tooling and dependencies in component designs
      - Include platform requirements in test documentation
    - Cross-platform considerations:
      - Planner: Documents platform-specific limitations in test documentation
      - Mocking strategy must isolate tests from platform differences
      - Integration/system tests require target hardware availability
  - P15.18 Test Constraint Summary

    | Constraint | Rule |
    |---|---|
    | Unit tests | Mandatory for every component |
    | System/acceptance/performance tests | Target platform only |
    | Progressive validation | Stages 1→2→3 in order, no skipping |
    | Document closure | Requires Stage 3 regression pass |
    | Coupling mismatch | Blocks workflow — resolve before proceeding |
    | External dependencies in unit tests | Always mocked |
    | Test files under tests/ | Permanent; never archived; changed only under P03/P04 after T04 closure |
    | Diagnostic scripts | Outside the repository; never committed |

[Return to Table of Contents](#table-of-contents)

## Workflow

See [workflow.md](workflow.md).

[Return to Table of Contents](#table-of-contents)

---

## Version History

| Version | Date       | Description |
| ------- | ---------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| 1.0     | 2025-10-30 | Initial enumeration |
| 1.1     | 2025-11-03 | Added T02 Change template and schema |
| 1.2     | 2025-11-03 | Added T03 Issue template and schema |
| 1.3     | 2025-11-03 | Added T04 Prompt template and schema |
| 1.4     | 2025-11-06 | Integrated IEEE/ISO standards-based directives: P00 (§1.1.11-§1.1.12), P02 (§1.3.5-§1.3.8), P03 (§1.4.5-§1.4.9), P04 (§1.5.5-§1.5.6), P05 (§1.6.2-§1.6.3), P06 (§1.7.2-§1.7.4), new P07 Quality Assurance (§1.8.1) |
| 1.5     | 2025-11-06 | Added T05 Test template and schema |
| 1.6     | 2025-11-06 | Replaced flowchart with revised version incorporating human review checkpoints, iterative cycles, and complete workflow loops |
| 1.7     | 2025-11-06 | Enhanced T04 Prompt template with output format controls to constrain Tactical Domain responses to code-only with minimal integration instructions |
| 1.8     | 2025-11-11 | Added P01 initialization square to Framework Execution Flowchart |
| 1.9     | 2025-11-11 | Added .gitignore specification to P01.2.2 |
| 2.0     | 2025-11-11 | Added pyproject.toml skeleton to P01.2.2 |
| 2.1     | 2025-11-12 | Specified GitHub Desktop as tagging mechanism in P00 1.1.11 Configuration Management |
| 2.2     | 2025-11-12 | Added P00 1.1.13 Tactical Domain Configuration and Appendix A: Tactical Domain Preset Specifications |
| 2.3     | 2025-11-13 | Added tests/ subfolder to src/ directory structure in P01.2.4 |
| 2.4     | 2025-11-13 | Enhanced P06 Test with sections 1.7.1a (test script creation), 1.7.5-1.7.9 (test organization, isolation, mocking, regression testing, lifecycle management) |
| 2.5     | 2025-11-13 | Added audit/ subfolder to workspace directory structure in P01.2.4 |
| 2.6     | 2025-11-13 | Added P08 Audit protocol establishing periodic compliance verification, audit deliverable requirements, and remediation workflow |
| 2.7     | 2025-11-13 | Added audit document class to P00 1.1.10 naming convention and updated P08 1.9.5 to use sequence numbering format |
| 2.8     | 2025-11-13 | Added P00 §1.1.3 Framework Application clarifying that Strategic Domain/2 separation applies to development workflow, not runtime architecture of generated applications. Renumbered subsequent P00 subsections §1.1.4-§1.1.13 |
| 2.9     | 2025-11-14 | Added P01 §1.2.5 traceability matrix skeleton directive and P05 §1.6.4 traceability matrix structure specification. Renumbered P01 §1.2.4 to §1.2.6 |
| 3.0     | 2025-11-14 | Replaced MCP communication with filesystem communication for Strategic Domain↔Tactical Domain (P00 1.1.7-1.1.8-1.1.9-1.1.11); removed LM Studio references; simplified T04 template; updated flowchart; deleted Appendix A |
| 3.1     | 2025-11-14 | Added P09 Prompt protocol; separated prompt management from trace; created workspace/prompt/ folder; updated P00 §1.1.10 document class list; updated P08 §1.9.3 audit scope to P00-P09 |
| 3.2     | 2025-11-16 | Removed prompt iteration numbering (P09 §1.10.2, §1.10.5); GitHub version control replaces iteration-based versioning |
| 3.3     | 2025-11-19 | Enhanced P00 Control (§1.1.7) and Communication (§1.1.8) with strategic/tactical clarification and MCP filesystem awareness; Added semantic versioning standard to P01 Versioning (§1.1.13); Added workspace/ai/ directory to P01 folder structure (§1.2.6) and .gitignore (§1.2.2); Added visual documentation requirements to P02 (§1.3.10) for embedded Mermaid diagrams; Enhanced T01 Design template with visual_documentation section; Enhanced T03 Issue template with prerequisites, reproducibility_conditions, prevention, and verification_enhanced sections |
| 3.4     | 2025-11-20 | Restructured instruction document directives: moved P00 §1.1.11 to P09 §1.10.6; deleted embedded markdown template; converted to point-by-point directive structure; renumbered P00 §1.1.12-§1.1.13 to §1.1.11-§1.1.12 |
| 3.5     | 2025-11-20 | Enhanced P00 §1.1.11 Configuration Management with configuration audit procedure directives; added config-audit template and process requirements; established baseline verification workflow |
| 3.6     | 2025-11-21 | Enforced one-to-one issue-change coupling: replaced P03 §1.4.1-§1.4.2 requiring exclusive issue-to-change relationships; added P04 §1.5.7 Issue-Change Coupling with bidirectional linkage verification |
| 3.7     | 2025-11-26 | Restructured P02 Design into three-tier hierarchy: Tier 1 System Architecture (§1.3.1-§1.3.2), Tier 2 Domain Decomposition (§1.3.3-§1.3.4), Tier 3 Component Decomposition (§1.3.5-§1.3.6); added human review gates after each tier; added Design Hierarchy Naming Convention (§1.3.7), Cross-Linking Requirements (§1.3.8); updated P00 §1.1.8 to specify Tier 3 component designs in T04 prompts; added tier naming convention to P00 §1.1.10 |
| 3.8     | 2025-11-28 | Implemented iteration-based document coupling with lifecycle management: Added iteration field and coupled_docs section to all templates (T02-T06); Enhanced P00 §1.1.10 with iteration tracking and git commit requirements; Created P00 §1.1.13 Document Lifecycle Management defining active/closed states, closure criteria, archival procedures; Added closed/ subfolders to P01 §1.2.6; Enhanced P03 §1.4.2, P04 §1.5.7, P06 §1.7.12-§1.7.13, P09 §1.10.2 with iteration synchronization and coupling requirements; Created T06 Result template and schema |
| 3.9     | 2025-11-28 | Added Python virtual environment and distribution build support: Added venv/, dist/ directories to P01 §1.2.6 folder structure; Added Python build artifacts to P01 §1.2.2 .gitignore (venv/, .venv/, *.pyc, __pycache__/, .pytest_cache/, dist/, build/, *.egg-info/); Created P01 §1.2.7 Virtual Environment Setup with consolidated setup script; Renamed P01 §1.2.2 to §1.2.8 Python documents containing pyproject.toml; Created P06 §1.7.14 Distribution Creation with human-executed directives for build artifact management and distribution creation after tests pass |
| 4.0     | 2025-11-28 | Integrated traceability matrix updates into workflow flowchart: Added P05 matrix update nodes after design approval (Trace1), code generation completion (Trace2), test execution (Trace3), and change implementation (Trace4); ensures bidirectional traceability maintained throughout development lifecycle |
| 4.1     | 2025-11-28 | Added P08 §1.9.9 Audit Closure with closure criteria, process, archival procedures, and reopening constraints; added workspace/audit/closed/ to P01 §1.2.6 folder structure; added audit closure criteria to P00 §1.1.14.3 and audit closed subfolder to P00 §1.1.14.5  |
| 4.2     | 2025-11-30 | Enhanced P06 Test with progressive validation strategy (§1.7.15), test type selection criteria (§1.7.16), platform execution specifications (§1.7.17); updated workflow flowchart to incorporate progressive validation phases and platform-specific testing requirements |
| 4.3     | 2025-12-03 | Added workspace/proposal/ directory: Added proposal document class to P00 §1.1.10; added workspace/proposal/ and workspace/proposal/closed/ to P01 §1.2.6 folder structure; added proposal directories to P01 §1.2.2 .gitignore |
| 4.4     | 2025-12-03 | Added P00 §1.1.14 Logging Standards: environment-based log level control, flat file format, rotation policy, test/production mode separation |
| 4.5     | 2025-12-04 | Simplified human handoff mechanism: Replaced P00 §1.1.8 and P00 §1.1.9 instruction document creation with conversational command delivery; replaced P09 §1.10.3 Instruction Documents with Human Handoff providing ready-to-execute commands directly in conversation; removed P09 §1.10.5 Instruction Document Creation (now covered by §1.10.3); eliminates redundant prompt-NNNN-instructions.md files while maintaining domain separation |
| 4.6     | 2025-12-04 | Added P00 §1.1.15 Knowledge Base: Both domains must consult workspace/knowledge/ when creating documents or code; established institutional knowledge capture; added knowledge/ to P01 §1.2.6 folder structure; enhanced T04 Prompt context with knowledge_references field |
| 4.7     | 2025-12-10 | Enhanced P09 §1.10.3 Human Handoff: Replaced single command format with structured approach providing governance, design, and prompt locations to Tactical Domain; changed execution from terminal command to paste-into-Tactical Domain workflow |
| 4.8     | 2025-12-11 | Enhanced P06 §1.7.3 Test Script Creation: clarified pytest generation as automatic precursor to test execution; added workflow sequence T05→pytest→execute; inserted D1_Generate_Tests node in flowchart between D1_Test_Doc and D1_Execute |
| 4.9     | 2025-12-11 | Test directory relocation: Moved tests/ from src/tests/ to project root; updated P01 §1.2.6 folder structure; updated P06 §1.7.3, §1.7.7, §1.7.11 path references; resolves Python import conflicts and aligns with pytest ecosystem standards |
| 5.0     | 2025-12-11 | Added explicit document closure node to workflow flowchart: Inserted D1_Close node between H7 ence and completion; ensures archival procedure execution visible in workflow; aligns flowchart with P00 §1.1.14.4 archival directives |
| 5.1     | 2025-12-12 | Removed platform-specific assumptions from P06 §1.7.17 Test Execution Platforms: Replaced hardcoded references to Raspberry Pi, MacOS, nmcli, systemd, sockets with generic development/target deployment platform terminology; added Platform specification guidance directing platform details to project design documents; eliminates inappropriate context bleed across projects with different deployment targets |
| 5.2     | 2025-12-12 | Enhanced T01 Design template with explicit platform specifications: Added development_environment (platform, python_version, toolchain) and target_platform (type, os, architecture, constraints) sections; updated T01 schema with corresponding validation rules; provides structured platform documentation aligned with P06 1.7.17 test execution requirements |
| 5.3     | 2025-12-12 | Template externalization: Split T01-T06 templates into separate files in /templates/ directory; implemented UUID-based document coupling replacing NNNN sequence numbering (8-character hex format: ^[0-9a-f]{8}$); updated all protocol sections and schemas with UUID patterns; maintains backward compatibility through GitHub history |
| 5.4     | 2025-12-13 | Clarified P01 1.2.6 Project folder structure: Added note that structure applies to projects using the framework, not to LLM-Governance-and-Orchestration repository itself which contains only ai/, doc/, and templates/ directories |
| 5.5     | 2025-12-13 | Added P00 §1.1.17 Templates: Explicit template location specification (ai/templates/); Updated protocol sections P02 §1.3.1/§1.3.3/§1.3.5, P03 §1.4.1, P04 §1.5.1/§1.5.4, P06 §1.7.2, P09 §1.10.2 with template read directives; Replaced internal markdown anchor references with explicit filesystem paths |
| 5.6     | 2025-12-13 | Added P10 Requirements protocol: Systematic requirements capture before design (§1.11.1-§1.11.6); Created T07 Requirements template in ai/templates/; Added workspace/requirements/ and workspace/requirements/closed/ to P01.§1.2.6 folder structure; Updated workflow flowchart with requirements elicitation phase (Start → D1_Elicit → H_Req → D1_Baseline → D1_Design); Requirements baseline precedes master design creation; No iteration numbering, git history tracks changes |
| 5.7     | 2025-01-13 | Eliminated legacy 0000 sequence from master document naming: Changed from \<class\>-0000-master_\<name\>.md to \<class\>-\<name\>-master.md; Updated P00 §1.1.10, P01 §1.2.5, P02 §1.3.1/§1.3.7, P05 §1.6.4, P10 §1.11.2/§1.11.5; Suffix pattern enables clearer alphabetical sorting while maintaining master designation |
| 5.8     | 2025-01-13 | Clarified P00 §1.1.10 document naming conventions: Explicitly separated master document naming (no UUID) from all other documents (UUID required); Added concrete examples for both patterns; Removes ambiguity about UUID assignment criteria |
| 5.9     | 2025-01-13 | Added section symbol (§) notation throughout governance document: Replaced all section number references with § prefix for formal technical documentation aesthetics and improved reference precision; Updated all protocol sections (P00-P10), subsections, and version history references |
| 6.0     | 2025-01-28 | Added Tactical Domain 2.1.0 integration Phase 1: Skills Management (P00 §1.1.18→17), Context Optimization (P00 §1.1.19→18), .claude/ directory structure (P01 §1.2.6), CLAUDE.md requirement (P09 §1.10.3 with verification and UUID format correction), .gitignore additions (P01 §1.2.2) |
| 6.1     | 2025-01-28 | Added Tactical Domain 2.1.0 integration Phase 2: Checkpoint Strategy (P03 §1.4.8 with automatic rewind capability), Validation Hooks (P06 §1.7.15 PreToolUse/PostToolUse integration), Hook-Based Auditing (P07 §1.8.7 automated audit trail capture); Renumbered P03 subsections §1.4.9-§1.4.11 |
| 6.2     | 2025-01-28 | Added Tactical Domain 2.1.0 integration Phase 3: Wildcard Permissions (P09 §1.10.4 batch operation support), Automated Audits (P07 §1.8.3 Stop hook compliance checking), Exploration Phase (P02 §1.3.8 lightweight prototyping workflow); Renumbered P02 subsections §1.3.9-§1.3.15; Renumbered P09 §1.10.5 |
| 6.3     | 2025-02-13 | Enhanced P00 §1.1.15 Knowledge Base with behavioral standards specification: workspace/knowledge/behavioral-standards.yaml provides machine-readable behavioral constraints for autonomous execution contexts; T04 template v1.2 adds behavioral_standards section (source, enforcement_level); Example files in doc/examples/ (YAML, JSON Schema, validation script) |
| 6.4     | 2025-02-13 | Phase 2 refactoring: Model-agnostic terminology (Strategic/Tactical Domain), Ralph Loop Integration (§1.1.11), model implementation options (§1.1.4), multi-model orchestration support (§1.1.8), section renumbering (§1.1.12-§1.1.19), removed duplicate Logging Standards |
| 6.5     | 2025-02-18 | Implementation profile pattern: Replaced Claude-specific references with abstract equivalents — .claude/skills/ → <skills_dir>/, CLAUDE.md → tactical context file, .claude/ → <tactical_config>/; renamed §1.1.11 to AEL; removed duplicate §1.1.4 Tactical Domain line; .gitignore Tactical Domain section replaced with profile reference; P01 §1.2.6 folder structure uses abstract placeholders; P06 §1.7.15 and P07 §1.8.7 hook paths abstracted; P09 §1.10.3 context file references abstracted; implementation profiles created in ai/implementation-profiles/ |
| 6.6     | 2026-02-18 | Corrected path references doc/implementation-profiles/ → ai/implementation-profiles/ throughout; Added P01 §1.2.8 Implementation Profile Setup: profile selection, Claude profile (Claude Code install, CLAUDE.md, .claude/ structure), OLLama profile (OLLama install, model pull, Goose install, provider config, context file), AEL setup common to both profiles |
| 6.7     | 2026-02-18 | Section renumbering corrections: P01 §1.2.8↔1.2.9 (Python documents) and §1.2.9↔1.2.8 (Implementation Profile Setup) to restore sequential order; P00 §1.1.18→17 (Templates), §1.1.19→18 (Skills Management), §1.1.20→19 (Context Optimization) to close gap at §1.1.17 |
| 6.8     | 2026-02-18 | P01 §1.2.2 .gitignore: replaced profile-specific placeholder comment with explicit entries for both profiles (CLAUDE.local.md, .claude/settings.json, .goosehints.local, .goose/ralph/); removed redundant .gitignore instruction from P01 §1.2.8 |
| 6.9     | 2026-02-18 | P01 §1.2.2 .gitignore: extended Tactical Domain section with .claude/commands/ and .goose/recipes/ to cover all known non-shared subdirectories for both profiles |
| 7.0     | 2026-02-18 | Added `bin/` directory to P01 §1.2.6 project folder structure; added Integration Scripts directive to P00 §1.1.11 AEL: project-scoped scripts reside in `<project>/bin/`, global installation not required |
| 7.1     | 2026-02-25 | Added Goose recipe integration to P01 §1.2.4: copy `ai/goose/recipes/` from framework to project, configure `ralph-loop.sh` with project-absolute recipe path; updated P01 §1.2.8 AEL setup to reference project-scoped recipes, removing `~/.config/goose/recipes/` install instruction |
| 7.2     | 2026-03-04 | Restructured repository: meta/ → framework/, src/ → skel/; Revised P01 §1.2.4: replaced manual ai/ copy with copy-from-skel/ workflow; skel/ is the deployable project skeleton maintained in the framework repository |
| 7.3     | 2026-03-04 | Renamed ai/implementation-profiles/ → ai/profiles/; renamed profile-claude-desktop.md → claude-desktop.md, profile-claude.md → claude.md, profile-ollama.md → ollama.md; updated all references in P00 §1.1.18, §1.1.19, P01 §1.2.8, P09 §1.10.3 |
| 7.4     | 2026-03-11 | Replaced Goose AEL with Python AEL orchestrator: removed ai/goose/, added ai/ael/ (orchestrator.py, mcp_client.py, parser.py, recipes); updated §1.1.11 state dir (.goose/ralph/ → .ael/ralph/), §1.2.2 .gitignore, §1.2.4 recipe path note, §1.2.8 AEL setup |
| 7.5     | 2026-03-11 | Narrowed scope to Apple Silicon + MLX: removed OLLama profile setup from §1.2.8; removed Goose/OLLama from §1.1.4 implementation options; deprecated docs/setup-goose.md, docs/setup-ollama-lmstudio.md, ai/profiles/ollama.md to deprecated/ |
| 7.6     | 2026-03-11 | Integrated AEL into workflow: replaced Tactical Domain black-box subgraph with AEL Ralph Loop + SHIP/BLOCKED decision; updated §1.1.8 command format; updated §1.1.11 Loop Exit traceability (SHIP→T06, BLOCKED→T03); updated §1.10.3 Human Handoff command format |
| 7.7     | 2026-03-12 | Added name registry: design-\<project\>-name_registry-master.md as incremental canonical element naming contract; P02 §1.3.16 registry structure; P02 §1.3.1/§1.3.3/§1.3.5 registry directives per tier; P02 §1.3.7 registry naming convention; P00 §1.1.10 registry master notation; P08 §1.9.3 naming consistency audit scope; P09 §1.10.2 element_registry prompt directive |
| 7.8     | 2026-03-14 | Added enhancement and requirement_change paths to P03 §1.4.1: creates T03 issue with type `enhancement` or `requirement_change` before T02 change document; resolves omission where T03 type enum had no accommodation for non-defect change requests |
| 7.9     | 2026-03-18 | Added P03 §1.4.12 Trivial Change Exemption: defines trivial and surgical change criteria; when all five criteria satisfied and human approval obtained, Strategic Domain may implement directly without T03, T02, T04, or AEL; git history is sole audit record |
| 8.0     | 2026-03-18 | Added P09 §1.10.2 tactical_brief directive: Strategic Domain populates concise AEL task payload (~200-400 tokens) in T04 prompt; orchestrator uses brief in preference to full document |
| 8.1     | 2026-03-20 | Added context budget: AEL orchestrator resolves context window from model config.json on disk; warn/abort thresholds enforced per phase iteration; context-budget.md written to state directory at startup for Strategic Domain; P09 §1.10.2 directive: Strategic Domain reads context-budget.md before authoring tactical_brief |
| 8.2     | 2026-03-20 | Added entry point verification directive to P04 §1.5.1 and P09 §1.10.2: Strategic Domain reads project entry point configuration (pyproject.toml [project.scripts] or equivalent) and confirms target file is in deployment path before specifying any file_path in T03 issue or T04 prompt; resolves issue c3e5b7d9 |
| 8.3     | 2026-03-24 | Added tactical_brief verification directive to P09 §1.10.2: Strategic Domain must verify tactical_brief is non-empty before issuing AEL command; T04 template v1.6 removes governance-only fields and fixes placeholder |
| 8.4     | 2026-03-25 | Added tactical_brief format constraint to P09 §1.10.2: tactical_brief must be authored in a ```yaml block with tactical_brief as root key; per-section prompts must not use ```text for §8.0; plain text blocks are invisible to orchestrator extract_tactical_brief function |
| 8.5     | 2026-03-25 | Orchestrator improvements from AEL log analysis: (1) extract_tactical_brief adds section-header fallback (Pass 2) recovering brief from plain fenced block under ## N.N Tactical Brief heading; fallback emits WARNING not DEBUG; (2) main_async pre-initialises rc=1 and logs `AEL end rc=N` in finally block to distinguish clean vs unclean termination; P09 §1.10.2: added directives clarifying max_iterations (outer cycles) vs phase_max_iterations (inner tool-call iterations) and AEL end log semantics |
| 8.6     | 2026-03-26 | Added P06 §1.7.18 Test Constraint Summary: quick-reference constraint table consolidated from testing-standards.md |
| 8.7     | 2026-03-26 | Removed behavioral standards directives from P00 §1.1.16: behavioral-standards.yaml, schema, and validator deprecated — no operational function in orchestrator; content duplicates governance protocols |
| 8.8     | 2026-03-29 | Extracted §2.0 Workflow flowchart to workflow.md; replaced §2.0 body with link; updated ToC entry and Prime Directive cross-reference |
| 8.9     | 2026-04-28 | Added ael-mcp integration: P00 §1.1.11 Claude Desktop Interface directive; P09 §1.10.3 Option A/B AEL execution (human executes or Strategic Domain launches via ael-mcp); P01 §1.2.8 ael-mcp setup steps for Claude Desktop profile |
| 9.0     | 2026-04-30 | Added claude-omlx as Tactical Domain implementation option: §1.1.4 implementation options; §1.2.8 claude-omlx profile setup steps; fixed claude.md reference path (deprecated/ → profiles/) |
| 9.1     | 2026-06-14 | Consolidated framework footprint under ai/: relocated workspace/ → ai/workspace/ across P00–P10 path references; loop state .ael/ralph/ → ai/state/ralph/ (§1.1.11); updated §1.2.2 .gitignore and §1.2.6 folder structure for ai/ layout; added ai/state/ and ai/dashboard-alerts.md; documented fork isolation mode; CLAUDE.md retained at project root (Claude Code profile) |
| 9.2     | 2026-06-16 | Updated P01 §1.2.4: replaced skel/ copy workflow with bin/propagate.sh; framework is now a single unified ai/ directory |
| 9.3     | 2026-06-16 | §1.1.17: T01-T06 → T01-T07; added T07-requirements.md to file list; §1.1.16: knowledge/ made optional; §1.2.6: knowledge/ marked optional; §1.3.8: removed mandatory knowledge/ directive |
| 9.4     | 2026-06-16 | P08 §1.9: merged duplicate "Audit Closure" sections — former §1.9.7 (short form) folded into former §1.9.9 (subsectioned form); renumbered §1.9.8 Audit Trail → §1.9.7, merged Audit Closure §1.9.9 → §1.9.8 (subsections §1.9.8.1–.4); updated cross-references in ai/doc/guide-audit-loop.md and docs/guide-audit-loop.md |
| 9.5     | 2026-06-17 | Simplified Tactical Domain configuration: removed <tactical_config>/<skills_dir>/commands placeholders from §1.2.6; added ai/context.md (AEL profile) and .claude/ block (Claude Code profiles only) to §1.2.6; scoped §1.1.18 Skills Management to Claude Code profiles; updated §1.1.19 context file paths per profile |
| 9.6     | 2026-06-17 | Added ai/context.md template; ralph-work.yaml v1.3.0 reads project_root/ai/context.md at task start; §1.1.19 notes AEL auto-load behaviour |
| 9.7     | 2026-06-17 | Renamed ai/workspace/admin/ → ai/workspace/report/ in §1.2.2 .gitignore template and §1.2.6 folder structure; added report/closed/ to §1.2.6 and §1.1.14.5 |
| 9.8     | 2026-06-25 | Added P03 §1.4.1 exception: initial implementation from approved design does not require issue or change documents; forward path is design → T04 → execution → review; corrective loop triggered only by AEL BLOCKED or test failure |
| 9.9     | 2026-06-28 | P08 §1.9: added §1.9.9 Audit Modes (strategic / tactical); split §1.9.4 into §1.9.4.1 strategic-led and §1.9.4.2 tactical-led (AEL audit loop); §1.9.2 mode-selection note; §1.9.5 T08 template and tactical archive note; registered T08-audit.md in §1.1.17 Templates and the ToC; append-only, existing §1.9.x not renumbered |
| 9.10    | 2026-07-02 | P09 §1.10.2: prompt creation clause conditioned on source_ref (design-sourced vs change-sourced, §1.4.1 exception); tactical_brief/context-budget directives scoped to target_profile == ael; coupled_docs directives conditioned on source_ref; P03 §1.4.1: added cross-reference to P09 source_ref discrimination; resolves issue-713437bc (T04 schema hard-coded AEL-exclusivity and change-document-exclusivity, contradicting §1.4.1 exception and multi-profile Tactical Domain architecture) |
| 9.11    | 2026-07-08 | P01 §1.2.8 and P09 §1.10.2: replaced retired `budget.py` file-existence precondition with orchestrator.py's own tiered context-window resolver (config.yaml override → live omlx_model_status query → per-model config.yaml override → unknown); context-budget.md now written automatically at AEL startup; Strategic Domain gate is a direct omlx_model_status call rather than a file-existence check (change-d42e64a9, Stream B) |
| 9.12    | 2026-07-17 | P06 §1.7.15 Validation Hooks made mandatory for claude_code/claude_omlx profiles; P00 §1.1.18 adds canonical skill source ai/skills/ and mandatory skill entry (ai/skills/validation/run-tests.md); P01 §1.2.6 corrected .claude/ git-tracking comment (was incorrectly marked wholly excluded) and expanded tree; P01 §1.2.8 adds mandatory skill provisioning step to both Claude Code profiles; P01 §1.2.2 .gitignore corrected .claude/settings.json → .claude/settings.local.json to match Claude Code's team-shared-settings convention |
| 9.13    | 2026-08-19 | P09 §1.10.3 added Option C — Claude Code manual invocation (claude_code/claude_omlx profiles), documenting the human-issued task instruction cross-referenced to ai/profiles/claude-code.md §5.0 |
| 9.14    | 2026-08-19 | P09 §1.10.3: corrected heading “presents AEL execution options” → “presents Tactical Domain execution options”, since Option C is not an AEL path (issue raised via GTach ai/task.md) |
| 9.15    | 2026-08-19 | P06 §1.7.15: corrected stale reference ai/profiles/claude.md → ai/profiles/claude-code.md (claude.md was an obsolete duplicate, identified via GTach ai/profiles/ audit) |
| 9.16    | 2026-08-21 | Added P00 §1.1.20 Task Register: ai/task.md open-work index, exempt from §1.1.10 naming and §1.1.14 lifecycle; added task.md to §1.2.6 folder structure; concept sourced from GTach ai/task.md |
| 10.0    | 2026-09-22 | **Breaking.** Protocol and template identifiers renumbered into workflow order, and positional citations replaced by protocol-relative ones. Protocols are now two bands: cross-cutting P00 Governance, P01 Trace (was P05), P02 Audit (was P08), P03 Issue (was P04), P04 Change (was P03); lifecycle P10 Project Initialization (was P01), P11 Requirements (was P10), P12 Design (was P02), P13 Prompt (was P09), P14 Quality (was P07), P15 Test (was P06). P05 and P16-P19 are reserved and carry no content. Templates renumbered into document-creation order and renamed: T01 Requirements (was T07), T02 Design (was T01), T03 Prompt (was T04), T04 Test (was T05), T05 Result (was T06), T06 Issue (was T03), T07 Change (was T02), T08 Audit unchanged. Citations of the form §1.x.y are retired in favour of the dotted fully-qualified form Pnn.x.y; the section sign no longer appears in a protocol citation, and every heading carries its citation string verbatim. This document is restructured so that each protocol is a top-level section keyed by its identifier and clause numbers are local to it, which decouples a citation from a protocol's ordinal position and makes any future reordering a mapping-table edit rather than a corpus-wide substitution. Appendix A carries the permanent old-to-new alias tables; the frozen historical corpus in dev/ and every closed/ directory cites the retired scheme and is read through it. Executed mechanically by dev/tools/migrate_identifiers.py from dev/tools/mapping.yaml; 654 substitutions across 32 files, 10 of 10 verification checks passing, and 1086 clause lines preserved exactly. Downstream projects remain pinned at 9.16 until propagated. See dev/proposals/proposal-eb782f83-protocol-template-reordering.md. |
| 10.1    | 2026-09-23 | Added P11.7 Framework Development Requirements: dev/ requirements are prose with FR/NFR/CON tables; T01 applies to downstream projects. P10.8: corrected claude-code.md reference link to profiles/claude-code.md. Non-breaking. |
| 10.2    | 2026-09-23 | Reconciled audit closure: P00.14.3 defers to P02.8; P02.8.2 follow-up audit required when remediation changed source code, waivable by the human with a recorded waiver otherwise. Non-breaking. |
| 10.3    | 2026-09-23 | P10.6: ai/ holds framework files and the declared project files only; other project files belong outside ai/ and are relocated to ai-local/ by bin/propagate.sh. Added ai-local/ to the layout. Non-breaking. |
| 10.4    | 2026-09-23 | P10.6: logs/ added to the declared project set and layout; bin/propagate.sh never deletes — retired framework files are relocated to ai-local/ with project files, labelled, for human deletion. Non-breaking. |
| 10.5    | 2026-09-23 | P10.6: locally edited framework files are backed up to ai-local/ before propagation overwrites them. Non-breaking. |
| 10.6 | 2026-09-25 | Project rename: title LLM Orchestration Framework → AI Governance and Orchestration Framework; LLM-G&O → AI-G&O in P10 and P11 notes. Historical row 5.4 unchanged. Non-breaking. |
| 11.0 | 2026-09-25 | Layout and terminology migration (change-5bcd46ad): governance model at ai/governance/software-engineering/; ai/ael/ → ai/engine/; project configuration ai/ael/config.yaml → ai/config.yaml; state ai/state/ralph/ → ai/state/; terms AEL → engine, Ralph Loop → loop, RALPH-BLOCKED.md → BLOCKED.md, .ralph-complete/.ralph-timeout → .complete/.timeout, target_profile ael → engine (legacy value accepted); ael-mcp → engine-mcp in ai/engine/mcp/; govwatch retired (overwatch remains). P10.6 layout and ownership updated. Breaking: downstream projects run bin/migrate-layout.sh, then bin/propagate.sh --allow-major. |
| 11.1 | 2026-10-01 | P10.4 recipe location: audit recipes moved to the governance model; run types declared in manifest.yaml (change-e58fd295) |
| 11.2 | 2026-10-01 | P10.6: ai/approvals.yaml declared as a project file (operator approvals, change-ee5357ec) |
| 11.3 | 2026-10-01 | P00 engine-mcp: work_status tool; loop and worker runs only for T03 prompts inside ai/workspace/ (change-793992ae) |
| 12.0 | 2026-10-01 | Terminology: Strategic Domain → planner, Tactical Domain → worker and reviewer (change-155cc014) |
| 12.1 | 2026-10-01 | P00.4–P00.7 two-domain wording replaced; P10/P13.3 context file wording; P00.11 and P13.3 approvals recorded with approve.py and re-approval after edits; P13.1 worker/reviewer compound (audit-14e05e35 M-03, L-05, L-15; change-82dbf16a) |
| 12.2 | 2026-10-01 | P00.11 state files: review-result.txt not read; P13.3 task file must be the approved prompt in ai/workspace/prompt/ (change-82dbf16a iteration 2, audit-14e05e35 follow-up) |
| 12.3 | 2026-10-09 | P15.3, P15.7, P15.10, P15.11, P15.15, P15.18: every file under tests/ is permanent and is never archived; ephemeral validation scripts retired; diagnostics run outside the repository; component subdirectories optional; test files named by behaviour with covered UUIDs in the module docstring; T04 closes after a full-suite pass with pytest path and commit in notes; closed tests change only under P03/P04 (sourced from GTach). Non-breaking. |
| 12.4 | 2026-10-23 | P00.20: task register holds all open work (open triples, items not yet raised, deferred and parked items) in a four-column table with a leading Status keyword (sourced from GTach). P11.7 (framework-development requirements) and the P10.6 framework-repository notes removed; they apply only to the framework repository and are kept there. P11.7 reserved. Non-breaking. |
| 12.5 | 2026-10-23 | P10.6: framework source organised by component; ai/src/ replaced by ai/webui/ (Overwatch) and ai/core/ (reserved) (change-14cf601f). Non-breaking. |
| 12.6 | 2026-11-03 | Internal links changed from Obsidian anchor syntax to GitHub heading anchors; Table of Contents formatted as a bulleted list. Non-breaking. |
| 12.7 | 2026-11-04 | P00.10 cross-linking and P12.9: GitHub heading anchors replace Obsidian internal link syntax for all documents; anchor rule stated. Non-breaking. |
| 12.8 | 2026-11-05 | P00.11 state files: `run.json` run record (change-b8a6c445). Non-breaking. |
| 12.9 | 2026-11-07 | Appendix A.5: `schema_type` class words, numbered values accepted as aliases, class inferred from the root key for active documents; P00.14.3 and T04: test status `superseded` (change-e4428fd5). Non-breaking. |
| 12.10 | 2026-11-07 | Appendix A.5: YAML that does not parse is reported (error, or warning for a closed record); `closed/` judged below the workspace directory (change-9377f9b9). Non-breaking. |
| 12.11 | 2026-11-11 | P10.2 .gitignore: removed ai/workspace/proposal/ and ai/workspace/proposal/closed/; added ai-local/. P10.6 layout comments aligned: proposal/ no longer marked excluded; ai-local/ marked excluded from git. Non-breaking. |
| 12.12 | 2026-11-14 | Appendix A.5: the template schemas describe new documents; numbered `schema_type` values are valid for the checkers only (report-7e96c15c F-01). Non-breaking. |
| 12.13 | 2026-11-18 | P02.10 audit classes (verification, ad-hoc) and P02.11 triage and stop conditions; P02.2 verification trigger; P02.4.1 info severity; P02.6 disposition per P02.11; P02.8.2 follow-up audit replaced by the verification audit; T08 1.5: optional `class`, `observations` and `info` findings. Non-breaking. |
| 12.14 | 2026-11-25 | P02.2 milestone-based and baseline triggers are occasions for a human-requested ad-hoc audit; P02.11 high findings may be mitigated with documented human acceptance (P02.8.1); P02.7, P02.8.4 "follow-up" → verification; P13.2 `target_profile` value `mistral_vibe`; T08 1.6 `relationship` value `verification` replaces `follow_up` (report-2d9784da F-02, F-03; report-b80f9e6e F-01). Non-breaking. |
| 12.15 | 2026-11-30 | Appendix A.5: `linter.py` and `protocol_checker.py` report no finding on documents in `closed/` (immutable, P00.14.6); closed documents remain reference targets; pair findings are reported on an active document; the `(closed record)` warnings are retired (change-8df7d823). Non-breaking. |
| 12.16 | 2026-12-04 | P10.2 .gitignore: `ai/chat/sessions/`; P10.6: `ai/chat/` declared project-owned (web GUI profiles and sessions; never changed by propagation) and shown in the layout; layout comments for `ai/core/` and `ai/webui/` updated; manifest `documents:` block (template metadata) added (change-b82c3087). Non-breaking. |

---
[Return to Table of Contents](#table-of-contents)

---

Copyright (c) 2026 William Watson. MIT License.

---

## Appendix A — Identifier Aliases

Permanent. It is never removed, and it is corrected only under `P04`.

**Scope.** This appendix resolves identifiers written under the scheme retired
at governance v10.0. Apply it to:

- every `closed/` directory throughout the repository;
- the development corpus in `dev/` dated before 2026-09-22, excluding the
  `eb782f83` document set;
- version-history sections anywhere in the corpus, including in this document
  and in files otherwise written in the current scheme.

Do **not** apply it to:

- `dev/smoke/ai/`, which is regenerated from `ai/` and is current-scheme
  throughout;
- the `eb782f83` proposal, requirements, design, baseline report, audit brief
  and audit report, which were written in the current scheme.

**Why the distinction matters.** Five protocol identifiers are valid under
both schemes and resolve to a *different* protocol under each:
`P01`, `P02`, `P03`, `P04`, `P10`. Seven of the eight template numbers behave the
same way. Applied to current-scheme text, this appendix silently resolves them
to the wrong protocol.
`P03 Issue` in a current-scheme document means Issue; resolved through A.1 it
would read as Change.

**Version histories.** A version-history entry records what was done under the
scheme in force when it was written. Those entries were deliberately excluded
from the migration, because rewriting them would falsify the record. Ninety-five
positional citations of the form `§1.x` survive in the live corpus on that
basis, together with roughly a hundred retired bare identifiers. Read every
version-history entry under this appendix, whatever scheme the rest of its
document uses.

### A.1 Protocol Aliases

| Retired | Name | Current |
|---|---|---|
| `P00` | Governance | `P00` |
| `P01` | Project Initialization | `P10` |
| `P02` | Design | `P12` |
| `P03` | Change | `P04` |
| `P04` | Issue | `P03` |
| `P05` | Trace | `P01` |
| `P06` | Test | `P15` |
| `P07` | Quality | `P14` |
| `P08` | Audit | `P02` |
| `P09` | Prompt | `P13` |
| `P10` | Requirements | `P11` |

### A.2 Template Aliases

The bare-identifier column resolves a retired `T0n` used without its filename,
of which the frozen corpus holds several hundred.

| Retired identifier | Retired filename | Class | Current identifier | Current filename |
|---|---|---|---|---|
| `T01` | `T01-design.md` | design | `T02` | `T02-design.md` |
| `T02` | `T02-change.md` | change | `T07` | `T07-change.md` |
| `T03` | `T03-issue.md` | issue | `T06` | `T06-issue.md` |
| `T04` | `T04-prompt.md` | prompt | `T03` | `T03-prompt.md` |
| `T05` | `T05-test.md` | test | `T04` | `T04-test.md` |
| `T06` | `T06-result.md` | result | `T05` | `T05-result.md` |
| `T07` | `T07-requirements.md` | requirements | `T01` | `T01-requirements.md` |
| `T08` | `T08-audit.md` | audit | `T08` | `T08-audit.md` |

### A.3 Citation Rule

Retired citations take the positional form `§1.<ordinal>.<a>[.<b>]`, where
`<ordinal>` is the protocol's position in the retired document. Current
citations are dotted and fully qualified: `<identifier>.<a>[.<b>]`.

| Retired ordinal | Retired protocol | Current prefix |
|---|---|---|
| `§1.1` | `P00` Governance | `P00` |
| `§1.2` | `P01` Project Initialization | `P10` |
| `§1.3` | `P02` Design | `P12` |
| `§1.4` | `P03` Change | `P04` |
| `§1.5` | `P04` Issue | `P03` |
| `§1.6` | `P05` Trace | `P01` |
| `§1.7` | `P06` Test | `P15` |
| `§1.8` | `P07` Quality | `P14` |
| `§1.9` | `P08` Audit | `P02` |
| `§1.10` | `P09` Prompt | `P13` |
| `§1.11` | `P10` Requirements | `P11` |

### A.4 Reserved Identifiers

| Identifier | Intended protocol |
|---|---|
| `P05` | Continuous Integration |
| `P06` | *unallocated* |
| `P07` | *unallocated* |
| `P08` | *unallocated* |
| `P09` | *unallocated* |
| `P16` | Execution |
| `P17` | Release |
| `P18` | Deployment and Propagation |
| `P19` | Observability |

Reserved identifiers carry no content. A citation resolving to one is a
defect, not a reference.

### A.5 Retired Namespace — `schema_type`

Since governance 12.9 (change-e4428fd5), `metadata.schema_type` holds the
document's class word: `requirements`, `design`, `prompt`, `test`, `result`,
`issue`, `change` or `audit`. Templates T01, T02 and T04 to T08 emit it. T03
prompts carry no governance metadata.

The numbered values are retired but stay valid, so no document needs editing.
They are valid for `linter.py` and `protocol_checker.py` only. The JSON Schema
in each template describes a new document and lists the class word alone; the
checkers do not apply the template schemas to existing documents.
`linter.py` and `protocol_checker.py` resolve a document's class in this order:

1. A class word.
2. A numbered value of either scheme, `t01_` to `t08_` followed by a class word,
   as an alias for that class word (table below).
3. With no `schema_type`, the class of its root key (`prompt_info`, `test_info`,
   `result_info`, `issue_info`, `change_info`, `audit_info`), but only for a
   document outside `closed/` whose file name prefix is that class. A closed
   document without `schema_type` gets no class, so it is a reference target
   by file name only.
4. Any other value gives a warning naming the value.

| Class word | Template | Retired scheme | Template scheme |
|---|---|---|---|
| `requirements` | `T01-requirements.md` | `t07_requirements` | `t01_requirements` |
| `design` | `T02-design.md` | `t01_design` | `t02_design` |
| `prompt` | `T03-prompt.md` | `t04_prompt` | `t03_prompt` |
| `test` | `T04-test.md` | `t05_test` | `t04_test` |
| `result` | `T05-result.md` | `t06_result` | `t05_result` |
| `issue` | `T06-issue.md` | `t03_issue` | `t06_issue` |
| `change` | `T07-change.md` | `t02_change` | `t07_change` |
| `audit` | `T08-audit.md` | `t08_audit` | `t08_audit` |

Since governance 12.15 (change-8df7d823), `linter.py` and
`protocol_checker.py` report no finding on a document in `closed/`, because a
closed document is immutable (P00.14.6). Closed documents are still read as
reference targets: by file name, and by id when the class resolves, so that
references from active documents resolve. A finding about a pair of documents
is reported only when at least one of the pair is active, and on an active
document; its message is unchanged. Nothing checks that a document in
`closed/` carries a terminal status; moving it there is a human-accepted step
(P00.14).

In `linter.py`, a first YAML block that does not parse, or nests too deeply,
gives the error `YAML block does not parse: <problem>`; `protocol_checker.py`
skips the document. Both here and in item 3, `closed/` is a component of the
path below the workspace directory equal to `closed` (change-9377f9b9).
