# Layered Control Architectures for LLM-Based Multi-Agent Systems: A Synthesis of Orchestration Topology, Deterministic Runtime Enforcement, and Governance Evidence

## Abstract

Large language model (LLM) agents have moved from single-turn assistants to multi-step, tool-using systems that select external actions, maintain conversational state, and delegate subtasks under bounded autonomy. This shift has produced a class of layered extension architectures in which persistent context, on-demand skills, isolated subagents, and deterministic lifecycle hooks are separated into distinct control planes. This paper synthesizes the empirical and theoretical literature on these architectures. It argues that the consequential design distinction is not between role names or prompt templates but between *layers of different determinism*: guidance-loaded context that depends on model compliance, on-demand knowledge that is lazily loaded to conserve context budget, isolated delegation that narrows permissions through privilege attenuation, and deterministic runtime gates that execute outside the model’s decision process. Drawing on recent surveys of LLM-based orchestration, empirical studies of silent policy-violation failure modes, and operational readings of ISO/IEC 42001 and ISO/IEC 23894, the paper maps each layer to its corresponding coordination, enforcement, and governance function. It concludes that hierarchical–centralized topologies are the empirically grounded default for tool-using LLM agents, that deterministic gates recover a measurable class of failures that model self-report cannot detect, and that ISO management-system standards provide the appropriate governance vocabulary—provided their evidence model is extended from documentary artifacts to runtime-generated, machine-readable evidence at the action boundary.

**Keywords:** LLM-based multi-agent systems; agent orchestration; deterministic runtime enforcement; context economics; privilege attenuation; ISO/IEC 42001; ISO/IEC 23894


## 1. Introduction

A multi-agent system (MAS) in the classical sense is a system with more than one interacting agent, where interaction is structured by a communication topology and an orchestration policy. The classical literature established that coordination topology matters: centralized structures simplify decision-making and avoid inter-agent conflict, but they introduce single points of failure and communication bottlenecks; decentralized structures distribute control but complicate convergence and security. Contemporary LLM-based agents inherit these structural questions while introducing two constraints that the classical literature did not face.

First, the context window is an *economic* resource, not merely a technical limit. Re-reading cached context is cheap, but context growth compounds latency and cost, and fragmented delegation can itself introduce coordination overhead. Second, the model’s policy compliance is probabilistic rather than guaranteed. A tool-using agent may execute a well-formed call whose corresponding state transition is forbidden by domain policy, producing a *silent wrong state* that neither the tool error channel nor the agent’s self-report exposes. These two constraints jointly motivate a layered architecture in which different responsibilities are assigned to components with *different degrees of determinism*, rather than being collapsed into a single prompt or a single reasoning loop.

This paper synthesizes the architectural, empirical, and governance literature that bears on this problem. It proceeds in six stages: Section 2 defines the layered control model; Section 3 examines orchestration topology; Section 4 analyzes deterministic runtime enforcement; Section 5 addresses context economics and privilege attenuation; Section 6 maps the architecture onto ISO management-system standards; Section 7 discusses open problems; Section 8 concludes.


## 2. The Layered Control Model

### 2.1 Extension layers and their determinism profiles

Official documentation for production agent runtimes distinguishes extension mechanisms by *when* they enter the agentic loop: always-on context, on-demand capabilities, isolated execution contexts, and event-triggered automation. Community architectural analysis formalizes five layers: a memory layer (always-loaded project rules and repository maps), a knowledge layer (skills loaded only when the task matches), a guardrail layer (hooks that run outside the AI’s decision-making), a delegation layer (subagents with fresh context and narrowed permissions), and a distribution layer (packaged bundles). The critical observation is that these layers are not interchangeable: a rule that cannot afford to be skipped belongs in a hook, not in a document, because the document is guidance that is usually followed, whereas the hook is enforcement that fires every time.

This yields a determinism spectrum:

| Layer | Determinism | Primary function | Failure mode if misplaced |
|---|---|---|---|
| Persistent context / memory | Low (model-dependent) | Conventions, repository map, standing rules | Context bloat; rule neglect |
| On-demand skills | Medium (trigger-dependent) | Reusable knowledge and workflows | Paying for unused expertise; skill misrouting |
| Isolated subagents | Medium (delegation-dependent) | Scoped execution with narrowed permissions | Privilege leakage; coordination overhead |
| Deterministic hooks / gates | High (code-executed) | Pre-action inspection, post-action review, wrap-up | Gate logic defects; audit gaps |
| Permission configuration | High (policy-evaluated) | Tool allow/deny boundaries | Over-permission; blocked legitimate work |

The design implication is that *quality gates and security boundaries should not be encoded in the model’s reasoning*. When a policy-sensitive action is at stake, an external, inspectable enforcement layer is required because the model’s self-report cannot be trusted to surface silent violations.

### 2.2 From SOP injection to runtime-triggered knowledge

The closest classical antecedent is MetaGPT, which encodes Standardized Operating Procedures (SOPs) into prompt sequences and assigns role-specific agents to verify intermediate outputs, reducing compounded errors in collaborative software engineering. MetaGPT demonstrated that structured procedural knowledge improves coherence relative to chat-based multi-agent systems. The layered architecture extends this insight in two directions: procedural knowledge is *not* injected all at once but loaded on demand, and *enforcement* is not left to the prompt sequence but is instantiated in deterministic hooks. In this sense, the architecture can be read as an SOP library with runtime-triggered loading plus a separate enforcement plane.

### 2.3 Subagent isolation and the non-recursion invariant

Subagents are child agents with their own fresh context window and only the permissions their job requires; a subagent cannot spawn its own subagents, which keeps the parent in charge and prevents infinite recursion. This is not merely an implementation detail. It is a structural answer to two problems identified in the literature: context pollution across delegation tiers, and privilege erosion through delegation chains. The non-recursion invariant bounds the depth of the delegation graph, which in turn bounds the cognitive and authorization distance between the principal and any acting agent.

## 3. Orchestration Topology: Hierarchical–Centralized as the Grounded Default

Recent surveys propose a three-topology taxonomy—centralized, decentralized, and hierarchical coordination—each optionally augmented with a dynamic–adaptive control axis. Empirical work on multi-agent coordination shows that centralized structures introduce hierarchical verification and bottleneck control: the orchestrator communicates bidirectionally with subagents in a star topology, which simplifies conflict avoidance but concentrates failure risk.

For tool-using LLM agents, the hierarchical–centralized form has a specific justification that goes beyond classical MAS theory. The parent agent retains the coordination role while subagents execute in isolation and return summaries; the router—whether implicit in the parent loop or explicit as a separate role—selects the next step. The empirical literature on context engineering adds a further consideration: in multi-agent systems, each subagent should see only its own context, because data leakage between roles is both a controllability problem and an information-security problem. Hierarchical delegation with context isolation operationalizes this invariant. The price is coordination cost: agents that do not share context may duplicate work or execute tasks that are no longer necessary. The architecture therefore sits at a deliberate trade-off point: it accepts coordination overhead in exchange for bounded context, bounded privilege, and auditable delegation.

## 4. Deterministic Runtime Enforcement: Evidence and Mechanism

### 4.1 The silent policy-violation failure mode

A controlled study on the τ²-bench airline domain finds that on a budget agent, 78% of observed failures are silent wrong-state failures with no tool error, and the aggregate failure rate is reproducible across disjoint seeds rather than being sampling noise. A lightweight intervention—deterministic, read-only pre-execution gates that inspect the proposed call and current state before allowing a write—raises full-benchmark success from 29.6% to 42.0% (+12.4 percentage points, paired task-level bootstrap P = 0.0012), with the lift reproducing on a disjoint seed set. The effect is concentrated on tasks where the gates actually fire: success rises by +19.2 percentage points on firing tasks, while movement on non-firing tasks does not exclude zero. Negative controls bound the mechanism: gates help when tools are policy-permissive and add little where tools already self-enforce. The same failure mode persists at the frontier: a more capable model still attempts policy-violating writes, and the same gate suite improves success from 61.2% to 71.6% (+10.4 percentage points).

The bounded conclusion is precise: deterministic gates do not guarantee task success, but they *deterministically prevent a known class of silent policy-violating writes at the action boundary*. This is the empirical foundation for treating hooks and permission gates as a distinct control plane rather than as an optional prompt-engineering refinement.

### 4.2 From policy documents to executable guard code

A complementary line of work compiles company policy documents into verifiable guard code associated with tool use, integrating the guards at runtime so that compliance is checked before each agent action. The architecture is two-phase: an offline build-time stage that compiles policy into guards, and a runtime stage that enforces them. This mirrors the deterministic-gate finding: the enforcement artifact is ordinary code, inspectable and versionable, not a natural-language instruction embedded in a prompt.

### 4.3 Separation of action generation from action authorization

Enterprise governance work generalizes the same principle: agents increasingly call tools and modify infrastructure, creating a need to *separate action generation from action authorization*. A deterministic runtime governance layer evaluates structured actions against versioned policies, applies fixed deny > review > allow precedence, routes consequential actions to accountable human review, and records replayable tamper-evident audit state. In an evaluation spanning 60,000 oracle-labelled cases across five enterprise domains, the governance layer achieves zero observed aggregate false allows and zero observed governance attack success rate on the evaluated cases, while six ablations show that evidence gating, deny precedence, out-of-distribution fail-safe behavior, human review, contradiction handling, and temporal replay contribute complementary safety. The same evaluation exposes a measurable safety–utility trade-off and motivates evidence-aware, replayable governance as an independent control plane.

Taken together, these studies establish that the deterministic layer is not merely a “guardrail” in the colloquial sense. It is an *independent authorization plane* whose outputs are inspectable, replayable, and auditable, and whose safety properties are bounded but real.

## 5. Context Economics and Privilege Attenuation

### 5.1 Context as a production factor

The orchestration survey identifies token-cost structure as a core axis for comparing agent frameworks, alongside state-management granularity, failure-recovery options, and design philosophy. Token-economics work conceptualizes tokens as production factors, exchange media, and units of account, and analyzes multi-agent systems at the meso level through transaction-cost and principal–agent theories. The architectural consequences are direct: persistent context should be kept short because it is loaded every session; skills should be lazy-loaded because an agent can have expertise in many subjects without paying for all of them on every request; subagents should return summaries rather than full transcripts so the parent does not carry the child’s working context. Cached and uncached tokens differ in marginal cost by roughly an order of magnitude in production settings, which makes context architecture a first-order determinant of unit economics.

### 5.2 Isolation as an engineering invariant

Context isolation in multi-agent systems is increasingly treated not as a recommendation but as an *engineering invariant*: each subagent should see only its own context, and delegation should narrow permissions rather than propagate the parent’s full authority. The formal expression of this principle is privilege attenuation: upon sub-delegation, an agent cannot transfer its full set of rights to a child, only a strictly limited slice necessary for the subtask, with each link in the delegation chain further narrowing permissions. Empirical security work on delegation chains reaches the same conclusion: child authority must be attenuated and attributable to a parent grant, because authority to create a child is not authority for the child to inherit the parent’s full ceiling. The non-recursion invariant in subagent architectures is therefore best understood as a structural *bound on delegation depth*, complementing the permission-attenuation rule that bounds delegation breadth.

## 6. Governance Mapping: ISO/IEC 42001 and ISO/IEC 23894

### 6.1 ISO/IEC 42001: from documentary evidence to runtime evidence

ISO/IEC 42001:2023 specifies management-system requirements for artificial intelligence through Clauses 4 to 10: context, leadership, planning, support, operation, performance evaluation, and improvement. Its evidence model in classical AI management systems is often documentary and periodic. For agentic systems—where agents select tools, invoke external systems, maintain context, and produce operational side effects—evidence must also be *runtime-generated, machine-readable, and event-driven*. An operational reading maps each subclause to four elements: the control intent in ISO language, the runtime mechanism that satisfies the intent, the evidence artifact produced, and the verification method an auditor can execute. Twenty-six subclauses across Clauses 4 through 10 are mapped onto an eight-stage agent lifecycle, and four structural assumption shifts distinguish a classical AIMS from an agentic AIMS.

In the layered architecture, the components that most directly satisfy this runtime-evidence requirement are the deterministic hooks and permission configurations. Pre-action gates produce evidence of *what was proposed and whether it was allowed*; post-action hooks produce evidence of *what actually executed*; stop hooks produce evidence of *whether completion criteria were met*. These are precisely the runtime artifacts that an ISO/IEC 42001 auditor reading for agentic evidence would need. ISO/IEC 42001 does not certify a directory structure; it certifies an organizational management system. The architecture therefore provides *technical enforcement points* that an organization can cite as operational controls, provided those controls are incorporated into the AIMS scope, risk assessment, and continual-improvement cycle.

### 6.2 ISO/IEC 23894: control effectiveness at the action boundary

ISO/IEC 23894:2023 provides guidance on AI risk management, extending the ISO 31000 framework and emphasizing that controls must be verified for *operational effectiveness*, not merely documented. It requires a clear correspondence among specific risks, control measures, effectiveness verification, and residual risk, and it highlights permission control, security measures, human review, and escalation mechanisms as candidate controls. For agentic systems, this maps naturally onto the deterministic layer: a pre-execution gate is a permission control whose effectiveness can be measured by its firing rate and by the reduction in silent policy violations on firing tasks; a deny-precedence rule is a security control whose effectiveness can be measured by false-allow and attack-success metrics; a human-review route is an escalation control whose effectiveness depends on whether the reviewer has actual authority to intervene. The ISO/IEC 23894 emphasis on *verified effectiveness* is the appropriate governance counterpart to the empirical finding that deterministic gates recover a bounded but reproducible class of failures.

## 7. Open Problems and Limitations

Four open problems follow from the synthesis.

**Gate completeness and gate defects.** Deterministic gates prevent a known class of silent violations, but determinism is not soundness. The gate logic itself is ordinary code and can be incomplete, mis-specified, or bypassed through unanticipated argument structures. The evidence-gated governance literature explicitly treats evidence validation, deny precedence, out-of-distribution fail-safe behavior, and temporal replay as *complementary* safety mechanisms rather than as a single silver bullet. A rigorous theory of gate coverage for tool-using agents remains open.

**Coordination cost under isolation.** Context isolation reduces pollution and privilege leakage but introduces duplicate work and coordination overhead. The optimal granularity of delegation—how many subagents, how much context each returns, how the router selects among them—is not settled by current evidence. Token-economics work at the meso level suggests that transaction-cost and principal–agent frameworks are relevant, but empirical calibration across realistic workloads is still sparse.

**Evaluation under realistic non-determinism.** Agent evaluation is complicated by non-determinism, long-horizon credit assignment, tool and environment variability, and hidden costs such as retries and context growth. Deterministic-gate studies use paired task-level bootstrap and disjoint seed sets to bound sampling noise, which is methodologically appropriate, but the generality of the effect across domains and model families remains to be established.

**Standards evidence at the delegation boundary.** ISO/IEC 42001 and ISO/IEC 23894 provide the governance vocabulary, but neither standard was drafted with recursive, context-isolated LLM delegation in mind. Operational readings that map clauses to runtime mechanisms are a necessary bridge, but they are interpretations offered to implementers and auditors rather than canonical requirements. The delegation boundary—where authority is attenuated and where audit trails must remain attributable across hops—is a particularly under-specified region.

## 8. Conclusion

The layered control architecture synthesized here is best understood not as a collection of role prompts but as a *determinism-stratified coordination system*. Persistent context and on-demand skills handle the guidance and knowledge functions at low and medium determinism; isolated subagents handle delegation with context isolation and privilege attenuation; deterministic hooks and permission gates handle enforcement at high determinism, outside the model’s decision process. The empirical literature supports the placement of enforcement at the action boundary: silent policy-violating writes are a measurable failure mode that model self-report does not expose, and read-only pre-execution gates recover a reproducible fraction of them. The orchestration literature supports hierarchical–centralized topology as the grounded default for tool-using agents, with the caveat that isolation imposes coordination costs that must be managed through router design and summary discipline. The governance literature—ISO/IEC 42001 and ISO/IEC 23894—supplies the appropriate management-system vocabulary, provided its evidence model is extended from documentary artifacts to runtime-generated evidence at the action boundary. The open problems are not reasons to reject the architecture; they are the research agenda for making its safety claims precise, bounded, and auditable.


## References

**Classical multi-agent systems**

- Weiss, G. (Ed.). *Multiagent Systems: A Modern Approach to Distributed Artificial Intelligence*. MIT Press, 1999. ISBN 9780262232036 / 9780262731317.

**LLM-based multi-agent systems and orchestration**

- Xu, B. *AI Agent Systems: Architectures, Applications, and Evaluation*. arXiv:2601.01743, January 2026. DOI: 10.48550/arXiv.2601.01743.
- Zhu, Y., Liu, L., Yu, J., & Zhang, D. *LLM-Based Multi-Agent Orchestration: A Survey of Frameworks, Communication Protocols, and Emerging Patterns*. *Future Internet*, 18(6), 326, 2026. DOI: 10.3390/fi18060326.
- *A survey on LLM-based multi-agent systems: workflow, infrastructure, and challenges*. *Vicinagearth*, 1, article 9, 2024. DOI: 10.1007/s44336-024-00009-2.
- Hong, S., et al. *MetaGPT: Meta Programming for Multi-Agent Collaborative Framework*. arXiv:2308.00352, 2023/2024. DOI: 10.48550/arXiv.2308.00352.

**Deterministic runtime enforcement and governance**

- Reddy, V., & Challaram, S. R. *Reason Less, Verify More: Deterministic Gates Recover a Silent Policy-Violation Failure Mode in Tool-Using LLM Agents*. arXiv:2607.07405, 2026. DOI: 10.48550/arXiv.2607.07405.
- Zwerdling, N., Boaz, D., Rabinovich, E., Uziel, G., Amid, D., & Anaby Tavor, A. *Towards Enforcing Company Policy Adherence in Agentic Workflows*. In *Proceedings of EMNLP 2025: Industry Track*, pp. 595–606. DOI: 10.18653/v1/2025.emnlp-industry.41.
- Mohsenzadegan, K., et al. *VeriWeave Govern: Evidence-Gated Deterministic Runtime Governance for Enterprise AI Agents*. arXiv:2609.37457, 2026. DOI: 10.48550/arXiv.2609.37457.

**Context engineering, privilege attenuation, and token economics**

- *One cannot discuss context engineering without quality criteria*. arXiv:2603.09619, 2026.
- *Token Economics for LLM Agents: A Dual-View Study from Computing and Economics*. arXiv:2605.09104, 2026. DOI: 10.48550/arXiv.2605.09104.
- *DelegateGuard: Purpose-Bound Capabilities for Delegated LLM Agent Workflows*. arXiv:2610.16005, 2026. DOI: 10.48550/arXiv.2610.16005.
- *Cascading Instruction Influence: Indirect Prompt Injection in Hierarchical Multi-Agent Systems*, 2026.

**Agent runtime architecture documentation and analysis**

- Claude Code Documentation. *Extend Claude Code: CLAUDE.md, Skills, Subagents, Hooks, MCP, and Plugins*.
- MAX Research Collective. *Understanding Agent Skills, Hooks, Subagents, and Plugins: The Complete Architecture*. Zenodo, July 2026.

**ISO standards**

- ISO/IEC 42001:2023. *Information technology — Artificial intelligence — Management system*. ISO/IEC JTC 1. BSI adoption ISBN 978 0 539 15269 2.
- ISO/IEC 23894:2023. *Information technology — Artificial intelligence — Guidance on risk management*. Standards Australia adoption ISBN 978 1 76139 299 3; BSI adoption ISBN 978 0 539 28366 2.
- Thorali Kuppusamy Sarathi, E. *An Operational Reading of ISO/IEC 42001 Clauses 4 to 10 for Agentic AI Systems*. Zenodo, May 2026.