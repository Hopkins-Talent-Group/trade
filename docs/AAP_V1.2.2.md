# Annotation Architecture Process (AAP) V1.2.2

**Document ID:** AAP-GEN-001  
**Revision:** V1.2.2  
**Revision type:** Normative consistency corrections  
**Scope:** General-purpose  
**Status:** Proposed operational specification  
**Baseline:** AAP V1.2.1 (historical: V1.2, V1.1, V1.0)  
**Review input:** Review records in §16.6 (attribution unverified; provenance entries incomplete)

V1.2.2 preserves V1.2.1's architecture and corrects the V1.2.1 consistency findings: `revision` requirements reconciled across §§7.1 and 11.1; `artifact_ref` and `applicable_revision` added to the evidence object; §16.5 records relabeled as incomplete provenance entries; §7.2 supersession extended to §7.1.1; source-authority representation defined; VAL-09 mandatory provenance subset made testable; VAL-16 negative tests expanded to cover malformed reference objects; each negative condition given its own test ID; and the `criterion_ref` condition repeated in all §11.1 columns. This specification is self-contained.

## 1. Purpose

The Annotation Architecture Process (AAP) defines a reusable architecture and process for identifying, describing, referencing, connecting, verifying, and maintaining information across documents, systems, projects, and workflows. AAP makes information understandable, navigable, traceable, verifiable, and maintainable by humans and automated systems. AAP is not merely a labeling or hyperlinking convention; it establishes relationships between an information artifact, its meaning, authoritative source, revision, supporting evidence, accountable actors, and associated decisions.

## 2. Scope and Applicability

AAP applies to information artifacts including requirements, specifications, standards, tasks, work packages, project records, documents, datasets, research outputs, findings, defects, audit observations, source code, implementations, releases, tests, verification results, evidence, decisions, approvals, exceptions, actors, organizations, reviewers, and responsible roles. It can be adopted in repositories, document-management systems, knowledge bases, research environments, quality-management processes, compliance workflows, and multi-agent systems. Organizations may extend its schema and conventions without removing the mandatory core requirements.

**Logical components.** AAP Core (§§1–6), AAP Record Model (§§7–8), AAP Validation Engine (§§9–10), and AAP Conformance Framework (§§11–12). This document remains the normative source until a component is separately published and supersedes it under §7.2.

## 3. Normative Language

- **MUST:** Mandatory for conformance with the applicable requirement.
- **MUST NOT:** Prohibited.
- **SHOULD:** Recommended unless a documented exception exists.
- **SHOULD NOT:** Discouraged unless a documented justification exists.
- **MAY:** Optional.

A requirement is applicable only within the declared scope and conformance level of the implementation.

## 4. Core Principles

1. **Identity:** Important artifacts MUST have stable identifiers within a declared namespace.
2. **Semantic clarity:** Identifiers MUST have human-readable descriptions.
3. **Source authority:** References MUST identify the source appropriate to the meaning and authority of the information, and the source's authority status MUST be representable.
4. **Traceability:** Relevant relationships among requirements, work, evidence, and decisions MUST be explicit.
5. **Evidence integrity:** Claims MUST be distinguishable from plans, assumptions, opinions, and unverified statements.
6. **Accountability:** Artifact ownership and decision authority MUST be separately identifiable where applicable.
7. **Revision awareness:** Revision-sensitive references and evidence MUST identify the applicable version or revision.
8. **Consistency:** Annotation structures and status vocabularies MUST follow declared conventions.
9. **Auditability:** Material changes, verification outcomes, and decisions MUST preserve sufficient history.
10. **Human oversight:** Automated annotation MUST NOT imply human approval, authorization, or independent verification.

## 5. Architecture

### 5.1 Identity Layer

Stable identifiers are established for requirements and controls, tasks and work packages, documents and specifications, findings and defects, tests and evidence records, actors, organizations and roles, decisions and approvals, and data objects.

Identifiers MUST be unique within their declared namespace and MUST NOT rely on mutable titles, display names, or storage locations. An identifier SHOULD remain stable when its artifact is renamed or moved. If an identifier must change, the original MUST be retained as an alias or linked to its successor.

### 5.2 Semantic Annotation Layer

Each important identifier MUST have a concise description. Annotations SHOULD include name and description, artifact type, purpose and scope, responsible owner or role, applicable lifecycle status, relevant relationships, applicable revision, and claim classification when the annotation makes a factual or evaluative assertion.

Machine-readable identifiers MUST be preserved in source records, code, logs, and metadata. Human-readable explanations SHOULD accompany them in user-facing documentation.

### 5.3 Reference and Source Mapping Layer

Every annotated artifact MUST identify its authoritative source when one exists.

| Information | Preferred authoritative source |
|---|---|
| Requirements | Approved requirements specification |
| Tasks | Authorized work register or project tracker |
| Findings | Original audit or defect record |
| Implementation | Revision-pinned source code or implementation record |
| Decisions | Accountable decision record |
| Verification | Exact test, review, or evidence record |
| Bibliographic claims | Identifiable publication or bibliographic record |

References MUST be sufficiently precise to identify the relevant section, record, file, comment, revision, or other target.

#### 5.3.1 Source precedence and conflict resolution

Each adopting organization MUST define its own authority rules. When sources conflict:

1. Identify the conflicting claims and their revisions.
2. Determine each source's declared authority, scope, owner, and effective date.
3. Apply the organization's approved source-precedence policy.
4. Preserve both references and document the conflict.
5. Escalate unresolved conflicts to the designated authority.
6. Mark the affected annotation **UNRESOLVED** until an authorized disposition is recorded.

A newer timestamp alone MUST NOT automatically override a formally authoritative source. No automated agent or annotation tool may silently resolve a material authority conflict.

#### 5.3.2 Reference persistence

**Persistence classification is a property of each reference, not of the annotation record.** Every reference object (`source`, each `evidence` item, each `validation_refs` item, and `conformance_assessment_ref`) MUST carry a persistence class.

| Class | Description | Examples |
|---|---|---|
| P1 — Persistent identifier | Designed for durable resolution | DOI, ISBN, registered persistent identifier |
| P2 — Revision-pinned reference | Identifies a specific immutable revision | Full commit SHA, versioned artifact identifier |
| P3 — Stable record reference | Durable record within a managed system | Permanent issue or comment ID |
| P4 — Mutable location | Location that may change | Branch URL, latest-document URL, mutable webpage |
| P5 — Unverified reference | Destination or persistence not established | Unchecked link, unresolved external reference |

P1 and P2 SHOULD be preferred. P3 MAY be used when its identifier is stable and the hosting system provides suitable retention. P4 MUST be supplemented by revision, retrieval date, archived evidence, or another suitable means of identifying intended content when material claims depend on it. P5 MUST NOT be presented as verified evidence. A URL's existence does not establish the authenticity, authority, or correctness of its content.

#### 5.3.3 Source authority representation

The `source` reference object MUST carry an `authority` designation using the following vocabulary:

| Authority | Meaning |
|---|---|
| AUTHORITATIVE | The designated authoritative source for the claim under the organization's authority rules |
| ORIGINATING | The origin of the artifact, where no separate authority is designated |
| SECONDARY | A secondary or derivative source |
| UNVERIFIED | Authority has not been established |

Where the organization's authority rules are declared in a separate record, the source object MUST include `authority_declaration_ref` (a reference object). A source designated AUTHORITATIVE MUST have either an `authority_declaration_ref` or be listed in the organization's source-precedence policy referenced by the annotation. UNVERIFIED authority MUST NOT be presented as established authority.

#### 5.3.4 Bibliographic references

Bibliographic references MAY use recognized citation conventions, including DOI and ISBN identifiers and applicable citation standards such as ISO 690. AAP does not prescribe a universal citation style; the adopting organization MUST declare any required bibliographic profile separately.

### 5.4 Evidence and Provenance Layer

Claims and reported outcomes MUST be connected to supporting evidence where verification is required.

The following distinctions MUST be preserved: synthetic versus historical data; historical versus live observations; proposed versus implemented functionality; author-reported versus independently verified results; documentation versus runtime evidence; planned versus completed work; inference versus directly observed fact.

Evidence supporting one revision MUST NOT automatically be attributed to another revision without a documented applicability assessment.

#### 5.4.1 Mandatory provenance fields

For evidence supporting an L2 or L3 annotation, the following evidence-object members MUST be present (the complete object structure is normative in §7.1.1):

| Member | Requirement at L2/L3 | Meaning |
|---|---|---|
| `evidence_id` | MUST | Stable evidence identifier |
| `reference` | MUST | Reference to the evidence source (with `persistence_class`) |
| `persistence_class` | MUST | P1–P5 classification of the reference |
| `artifact_ref` | MUST | The artifact to which this evidence applies |
| `applicable_revision` | MUST | The revision to which the evidence applies, or `"not_applicable"` with `revision_applicability_note` |
| `origin` | MUST | Source or origin of the evidence |
| `collected_at` | MUST | Collection or execution date |
| `method` | MUST | Verification or collection method |
| `actor` | MUST | Responsible operator or reviewer |
| `verification_status` | MUST | Verification status |

`data_classification`, `integrity_information`, `limitations`, and `reviewer` are SHOULD. At L1, evidence is optional (MAY); if present, `evidence_id`, `reference`, `persistence_class`, `artifact_ref`, `applicable_revision`, and `verification_status` MUST be present.

### 5.5 Governance and Decision Layer

**Artifact ownership and decision authority MUST be distinguished.** Ownership requirements scale with conformance level:

- At **L3**, the artifact owner MUST be identified.
- At **L2**, the artifact owner SHOULD be identified.
- At **L1**, the artifact owner MAY be identified.

Where applicable, records SHOULD identify the execution or verification actor, decision owner, approver or authorized authority, decision date, decision rationale, and applicable evidence and revision. Automated systems MAY prepare annotations, evidence summaries, and recommendations; they MUST NOT claim human approval, independent review, or authorization without corresponding evidence.

## 6. Claim and Lifecycle Classification

### 6.1 Claim classification

| Classification | Meaning |
|---|---|
| VERIFIED | Supported by identified evidence and an applicable verification process |
| UNVERIFIED | Asserted but not yet sufficiently verified |
| ASSUMED | Accepted provisionally as an assumption |
| PLANNED | Describes intended future work or behavior |
| INFERRED | Derived from available information rather than directly observed |
| DISPUTED | Materially challenged or contradicted by identified evidence |

VERIFIED MUST identify its evidence and verification basis. It does not independently establish that evidence is authentic, complete, or sufficient for every possible use.

### 6.2 Artifact lifecycle states

| Lifecycle state | Meaning |
|---|---|
| DRAFT | Under preparation |
| ACTIVE | Current and maintained |
| ON_HOLD | A prerequisite prevents the required work from proceeding |
| UNRESOLVED | A material definition, reference, ownership, or authority issue remains open |
| DEPRECATED | Retained for history; no longer recommended for current use |
| SUPERSEDED | Replaced by an identified successor |
| ARCHIVED | Retained for historical reference without active maintenance |

**`ON_HOLD` replaces the V1.1 lifecycle state `BLOCKED`.** `BLOCKED` is reserved exclusively as a verification or decision outcome (§6.3) and MUST NOT be used as a lifecycle state. An artifact MUST NOT be marked SUPERSEDED unless its successor is identified. DEPRECATED and ARCHIVED do not mean deleted.

### 6.3 Verification and decision outcomes

| Outcome | Meaning |
|---|---|
| PASS | Applicable acceptance criteria are satisfied by sufficient evidence |
| FAIL | Applicable acceptance criteria are not satisfied |
| BLOCKED | Verification cannot proceed because a prerequisite is missing |
| SKIP | Intentionally not executed; never equivalent to PASS |
| NOT_APPLICABLE | The criterion demonstrably does not apply |
| DEFERRED | An accountable decision owner explicitly postpones a decision or action |

Every outcome MUST have a defined scope and applicable criterion; PASS and FAIL decisions MUST reference the criterion via `criterion_ref` (§7.1). SKIP MUST include a reason. NOT_APPLICABLE MUST include a justification. DEFERRED MUST identify the decision owner and, where practical, a review condition or target date. UNRESOLVED is an artifact or issue lifecycle condition, not a successful verification outcome.

**Vocabulary separation:** SKIP and DEFERRED are decision-level outcomes. They are **not** validation-gate results (§9.1). A validation check that cannot be completed is BLOCKED; a criterion that does not apply is NOT_APPLICABLE with a recorded justification.

## 7. Canonical Annotation Record

### 7.1 Logical field table (normative)

| Field | Requirement | Description |
|---|---|---|
| schema_version | Required | Version of the record format this record conforms to |
| id | Required | Stable identifier |
| namespace | Required | Identifier namespace |
| title | Required | Human-readable name |
| description | Required | Meaning and purpose |
| type | Required | Artifact classification |
| lifecycle_status | Required | Artifact lifecycle state (§6.2) |
| source | Required | Reference object (§7.1.1); MUST include `persistence_class` and `authority` |
| claim_status | Conditional — MUST be present when the record makes a material factual or evaluative claim | Classification of material claims (§6.1) |
| revision | **MUST at L2 and L3; at L1, MUST when any claim is revision-sensitive** | Applicable revision |
| owner | MUST at L3; SHOULD at L2 | Responsible artifact owner |
| relationships | Required at L2 | Linked or dependent artifacts (§8) |
| evidence | Required at L2 | Evidence reference objects (§7.1.1); each includes `persistence_class`, `artifact_ref`, and `applicable_revision` |
| decision_owner | Required where a decision exists (see §6.3) | Accountable decision authority |
| approver | Required where an approval claim is made; otherwise MAY be absent (null) | Authorized approving actor and approval record reference |
| decision | Conditional — present where a verification or decision outcome is recorded | Verification or decision outcome (§6.3) |
| criterion_ref | Required where `decision` ∈ {PASS, FAIL} | Reference to the acceptance criterion evaluated |
| decision_date | Required where `decision` is present | Date of recorded decision |
| validation_refs | Required at L3 | Array of validation reference objects (§7.1.1) |
| conformance_assessment_ref | Required at L3 | Reference object (§7.1.1) to the formal conformance assessment |
| supersedes | Conditional | Previous artifact or record |
| superseded_by | Conditional | Successor artifact or record |
| conformance_level | Required | L1, L2, or L3 |
| updated_at | Required | Last update timestamp |

**`persistence_class` is not a top-level record field.** It is a required member of every reference object.

Conditional fields MUST be present when their corresponding conditions apply. An absent decision MUST NOT be represented as an implicit approval. A record MUST NOT declare `conformance_level: L3` without `validation_refs` and `conformance_assessment_ref`.

#### 7.1.1 Reference object structure (normative)

Every reference object MUST contain at least `reference` and `persistence_class`. The following required members apply by reference type:

| Reference type | Required members beyond `persistence_class` |
|---|---|
| `source` | `reference`, `authority` (AUTHORITATIVE / ORIGINATING / SECONDARY / UNVERIFIED); `authority_declaration_ref` when authority is AUTHORITATIVE via a separate record; `revision` when revision-sensitive; `retrieved_at` when `persistence_class` is P4 or P5 |
| each `evidence` item | `evidence_id`, `reference`, `verification_status`, `artifact_ref`, `applicable_revision` (or `"not_applicable"` with `revision_applicability_note`), `origin`, `collected_at`, `method`, `actor` |
| each `validation_refs` item | `validation_id`, `reference`, `result` (PASS/FAIL/BLOCKED/NOT_APPLICABLE), `executed_at` |
| `conformance_assessment_ref` | `assessment_id`, `reference`, `assessed_at`, `assessed_level` |

`artifact_ref` MUST identify the artifact to which the evidence applies and SHOULD be a reference object or a stable artifact identifier within a declared namespace. `applicable_revision` MUST be a revision string or `"not_applicable"` with a `revision_applicability_note` giving the justification. A reference object MUST NOT omit `persistence_class`. A scalar string is not a valid substitute for a reference object in any field listed above.

### 7.2 Interim authority and supersession

Until a formal JSON Schema is published, **§7.1 (logical field table) and §7.1.1 (reference object structure) are the normative definition of the annotation record.** When the schema is published, the schema supersedes **both §7.1 and §7.1.1**; they are thereafter maintained as its human-readable rendering and MUST be kept consistent with it. Inconsistency between the schema and §7.1/§7.1.1 is a specification defect.

**Supersession authority:** authority to publish a component that supersedes the corresponding normative section resides with the adopting organization's designated specification authority. For this general-purpose document, that authority is the AAP document owner (a named role recorded in the adopting organization's profile). **Supersession MUST record:** the effective date, the schema/component version, a persistent reference (P1 or P2) to the published component, and the specification version it supersedes. Until such a record exists and is linked from this document, §§7.1 and 7.1.1 remain normative.

### 7.3 Illustrative JSON record

```json
{
  "schema_version": "1.2.2",
  "id": "REQ-001",
  "namespace": "example-project",
  "title": "Evidence traceability",
  "description": "Connect each material claim to its supporting source and revision.",
  "type": "requirement",
  "lifecycle_status": "ACTIVE",
  "claim_status": "VERIFIED",
  "source": {
    "reference": "https://example.org/specification",
    "persistence_class": "P4",
    "authority": "AUTHORITATIVE",
    "authority_declaration_ref": {
      "reference": "https://example.org/authority-policy",
      "persistence_class": "P3"
    },
    "revision": "v1.2.2",
    "retrieved_at": "2026-12-16T12:00:00Z"
  },
  "revision": "v1.2.2",
  "owner": { "actor_id": "ROLE-DOCUMENT-OWNER", "role": "Document owner" },
  "relationships": [ { "type": "verified_by", "target_id": "TEST-001" } ],
  "evidence": [
    {
      "evidence_id": "EVD-001",
      "reference": "https://example.org/evidence/001",
      "persistence_class": "P4",
      "artifact_ref": "REQ-001",
      "applicable_revision": "v1.2.2",
      "origin": "verification-run",
      "collected_at": "2026-12-16T11:30:00Z",
      "method": "automated-validator",
      "actor": "ROLE-VERIFIER",
      "verification_status": "VERIFIED"
    }
  ],
  "decision_owner": { "actor_id": "ROLE-REQUIREMENTS-OWNER", "role": "Requirements owner" },
  "approver": null,
  "decision": "PASS",
  "criterion_ref": "AC-001",
  "decision_date": "2026-12-16",
  "validation_refs": [
    {
      "validation_id": "VALRUN-001",
      "reference": "https://example.org/validation/001",
      "persistence_class": "P3",
      "result": "PASS",
      "executed_at": "2026-12-16T11:30:00Z"
    }
  ],
  "conformance_assessment_ref": {
    "assessment_id": "CONF-001",
    "reference": "https://example.org/conformance/001",
    "persistence_class": "P3",
    "assessed_at": "2026-12-16T11:45:00Z",
    "assessed_level": "L3"
  },
  "supersedes": null,
  "superseded_by": null,
  "conformance_level": "L3",
  "updated_at": "2026-12-16T12:00:00Z"
}
```

Values are illustrative, not actual verified project data. The example does not establish a complete JSON Schema or prove that referenced evidence exists. A production implementation MUST validate records against its published schema and local policy.

## 8. Relationship Model

| Relationship | Meaning |
|---|---|
| references | Points to another artifact |
| defines | Establishes a definition |
| derives_from | Originates from another artifact |
| implements | Implements a requirement or design |
| verifies | Provides verification for an artifact |
| validated_by | Links to a validation record or run |
| assessed_by | Links to a conformance assessment |
| supports | Supplies supporting evidence |
| contradicts | Conflicts with another claim or record |
| depends_on | Requires another artifact |
| owned_by | Identifies accountable ownership |
| approved_by | Identifies an approving authority |
| supersedes | Replaces an earlier artifact |
| superseded_by | Identifies a successor |

Relationship direction and target identity MUST be explicit. Implementations MAY extend the vocabulary while preserving the meaning of existing relationship types.

## 9. Annotation Workflow

1. **Identify** which artifact, requirement, claim, or decision requires annotation.
2. **Classify** its type, namespace, and stable identifier.
3. **Describe** its meaning, purpose, and scope.
4. **Reference** the authoritative source and applicable revision.
5. **Connect** relationships to relevant work, actors, and evidence.
6. **Validate** applicable structural, reference, provenance, and governance checks.
7. **Disposition** the outcome with accountable ownership (§9.2).
8. **Maintain** — revalidate affected annotations when sources, revisions, relationships, or decisions change.

### 9.1 Validation gate

| Gate result | Meaning |
|---|---|
| PASS | All mandatory checks for the declared conformance level pass |
| FAIL | One or more mandatory checks fail |
| BLOCKED | Required inputs or authority are unavailable |
| NOT_APPLICABLE | A check is excluded with a recorded justification |

**SKIP and DEFERRED MUST NOT be recorded as validation-gate results.** A check that cannot be completed is BLOCKED. A failed or blocked validation MUST NOT be represented as conformance. Exceptions MUST be documented, scoped, justified, and approved by the designated authority where required.

### 9.2 Decision disposition

The accountable decision owner records a decision outcome (§6.3) referencing the gate result. Where the decision is PASS or FAIL, `criterion_ref` MUST identify the criterion evaluated. Where the decision is DEFERRED, the decision owner and review condition MUST be recorded. A gate result of BLOCKED may be dispositioned as DEFERRED, but the artifact MUST NOT be marked conformant.

## 10. Validation and Acceptance Checks

| ID | Check | Pass condition | Required evidence |
|---|---|---|---|
| VAL-01 | Identifier uniqueness | No duplicate ID exists within the declared namespace | Namespace registry or uniqueness-check output |
| VAL-02 | Semantic completeness | Required title, description, and type are populated | Annotation record |
| VAL-03 | Source identification and authority | Required source is a reference object with `persistence_class` and `authority`; AUTHORITATIVE sources carry an `authority_declaration_ref` or policy reference | Source reference and authority declaration |
| VAL-04 | Reference resolution | Target resolves to the intended artifact or is explicitly marked unresolved | Link check or manual verification record |
| VAL-05 | Persistence classification | Every required reference object has a P1–P5 classification | Reference metadata |
| VAL-06 | Revision consistency | Revision-sensitive claims identify the applicable revision | Revision-pinned source |
| VAL-07 | Claim integrity | Material claims have an appropriate claim classification | Claim record and supporting evidence |
| VAL-08 | Evidence traceability | L2/L3 evidence objects include `artifact_ref` and `applicable_revision` (or a justified `"not_applicable"`) and link to the applicable artifact and revision | Evidence records |
| VAL-09 | Provenance completeness | The mandatory provenance members of §5.4.1 for the evidence type and level are recorded | Provenance metadata |
| VAL-10 | Status validity | Lifecycle and outcome tokens use declared vocabularies; `BLOCKED` is not used as a lifecycle state | Validated status fields |
| VAL-11 | Decision accountability | Required decisions identify an authorized decision owner | Decision record |
| VAL-12 | Conflict handling | Material source conflicts are resolved or marked UNRESOLVED | Conflict and disposition record |
| VAL-13 | Relationship integrity | Relationship targets exist or are explicitly unresolved | Relationship validation output |
| VAL-14 | Supersession integrity | SUPERSEDED artifacts identify successors; successors preserve predecessor references | Lifecycle records |
| VAL-15 | History preservation | Material changes and decisions remain traceable; prior versions recorded | Revision history or audit log |
| VAL-16 | Conformance consistency | Required fields and checks for the declared level are satisfied; L3 records carry well-formed `validation_refs` and `conformance_assessment_ref` reference objects | Conformance assessment |
| VAL-17 | Human authorization | Approval claims identify an authorized approving actor and decision record | Approval evidence |

A check passes only when its stated condition is demonstrated. Missing evidence is not a pass. Where a check cannot be completed because a prerequisite is unavailable, it MUST be marked BLOCKED rather than assumed successful. Validation output SHOULD record check ID, result, evaluator, execution date, scope, evidence, and limitations.

### 10.1 Negative-test requirements (normative)

Each distinct failure mode has an identifiable test case. A conforming validator MUST include negative test cases demonstrating rejection of at least:

- VAL-01: duplicate identifier within a namespace (TC-01N)
- VAL-02: missing title (TC-02N1), missing description (TC-02N2), missing type (TC-02N3)
- VAL-03: missing source (TC-03N1); source not a reference object (TC-03N2); source missing `authority` (TC-03N3); AUTHORITATIVE source without `authority_declaration_ref` or policy reference (TC-03N4)
- VAL-04: unresolved mandatory reference presented as resolved (TC-04N)
- VAL-05: `source` missing `persistence_class` (TC-05N1); evidence item missing `persistence_class` (TC-05N2); validation_refs item missing `persistence_class` (TC-05N3); conformance_assessment_ref missing `persistence_class` (TC-05N4)
- VAL-06: revision-sensitive claim without revision (TC-06N)
- VAL-07: material claim without `claim_status` (TC-07N)
- VAL-08: L2/L3 record without evidence (TC-08N1); evidence item missing `artifact_ref` (TC-08N2); evidence item missing `applicable_revision` (TC-08N3)
- VAL-09: missing `origin` (TC-09N1); missing `collected_at` (TC-09N2); missing `method` (TC-09N3); missing `actor` (TC-09N4); missing `verification_status` (TC-09N5)
- VAL-10: unrecognized lifecycle token (TC-10N1); unrecognized outcome token (TC-10N2); `BLOCKED` used as a lifecycle state (TC-10N3)
- VAL-11: decision without `decision_owner` (TC-11N)
- VAL-12: unresolved material conflict not marked UNRESOLVED (TC-12N)
- VAL-13: relationship target absent and not marked unresolved (TC-13N)
- VAL-14: SUPERSEDED artifact without `superseded_by` (TC-14N)
- VAL-15: missing or unrecoverable history for a material change or decision (TC-15N)
- VAL-16: L3 without `validation_refs` (TC-16N1); L3 without `conformance_assessment_ref` (TC-16N2); SKIP recorded as PASS or as a validation-gate result (TC-16N3); malformed `validation_refs` item — missing required member or invalid `result` token (TC-16N4); malformed `conformance_assessment_ref` — missing required member or invalid `assessed_level` (TC-16N5); declared level not satisfied by record fields (TC-16N6)
- VAL-17: approval claim without approver record (TC-17N)

### 10.2 Normative test-case mapping

Executable implementation is a Validation Engine (technical package) deliverable.

| Rule | Positive test | Negative test(s) |
|---|---|---|
| VAL-01 | TC-01P unique ID accepted | TC-01N |
| VAL-02 | TC-02P complete record accepted | TC-02N1, TC-02N2, TC-02N3 |
| VAL-03 | TC-03P valid source reference with authority accepted | TC-03N1, TC-03N2, TC-03N3, TC-03N4 |
| VAL-04 | TC-04P resolved target accepted | TC-04N |
| VAL-05 | TC-05P classified references accepted | TC-05N1, TC-05N2, TC-05N3, TC-05N4 |
| VAL-06 | TC-06P revision-pinned claim accepted | TC-06N |
| VAL-07 | TC-07P classified claim accepted | TC-07N |
| VAL-08 | TC-08P linked evidence accepted | TC-08N1, TC-08N2, TC-08N3 |
| VAL-09 | TC-09P complete provenance accepted | TC-09N1, TC-09N2, TC-09N3, TC-09N4, TC-09N5 |
| VAL-10 | TC-10P valid tokens accepted | TC-10N1, TC-10N2, TC-10N3 |
| VAL-11 | TC-11P authorized decision owner accepted | TC-11N |
| VAL-12 | TC-12P resolved conflict accepted | TC-12N |
| VAL-13 | TC-13P existing target accepted | TC-13N |
| VAL-14 | TC-14P supersession with successor accepted | TC-14N |
| VAL-15 | TC-15P history traceable accepted | TC-15N |
| VAL-16 | TC-16P conformant level accepted | TC-16N1, TC-16N2, TC-16N3, TC-16N4, TC-16N5, TC-16N6 |
| VAL-17 | TC-17P authorized approval accepted | TC-17N |

## 11. Conformance Levels

### 11.1 Mandatory field mapping by level

| Field | L1 — Identifiable | L2 — Traceable | L3 — Governed |
|---|---|---|---|
| schema_version, id, namespace, title, description, type | MUST | MUST | MUST |
| lifecycle_status | MUST | MUST | MUST |
| source (reference object with `persistence_class` and `authority`) | MUST | MUST | MUST |
| conformance_level | MUST | MUST | MUST |
| updated_at | MUST | MUST | MUST |
| revision | COND — MUST when any claim is revision-sensitive | MUST | MUST |
| claim_status | COND — MUST when material claim | COND — MUST when material claim | COND — MUST when material claim |
| relationships | MAY | MUST | MUST |
| evidence | MAY | MUST | MUST |
| owner | MAY | SHOULD | MUST |
| decision_owner | COND — MUST when decision exists | COND — MUST when decision exists | COND — MUST when decision exists |
| decision / decision_date | COND — MUST when an outcome is recorded | COND — MUST when an outcome is recorded | COND — MUST when an outcome is recorded |
| criterion_ref | COND — MUST when `decision` ∈ {PASS, FAIL} | COND — MUST when `decision` ∈ {PASS, FAIL} | COND — MUST when `decision` ∈ {PASS, FAIL} |
| approver | COND — MUST when an approval claim is made | COND — MUST when an approval claim is made | COND — MUST when an approval claim is made |
| validation_refs | — | — | MUST |
| conformance_assessment_ref | — | — | MUST |
| supersedes / superseded_by | COND — MUST when applicable | COND — MUST when applicable | COND — MUST when applicable |

### 11.2 Level definitions

**L1 — Identifiable:** the fields marked MUST in the L1 column, including the authoritative source reference with its persistence classification and authority designation, and the applicable core vocabulary (lifecycle §6.2, claim §6.1, outcome §6.3, relationships §8).

**L2 — Traceable:** all L1 requirements, plus the fields marked MUST in the L2 column, evidence objects carrying `artifact_ref` and `applicable_revision`, reference-resolution validation, and status and relationship consistency checks.

**L3 — Governed:** all L2 requirements, plus the fields marked MUST in the L3 column — including `owner`, `decision_owner` where decisions exist, `validation_refs`, and `conformance_assessment_ref` pointing to actual validation and conformance assessment records — and conflict-resolution procedures, supersession management, and human authorization evidence where approval is claimed.

An implementation MUST declare its conformance level and MUST NOT claim a higher level unless all mandatory requirements are met. **Declaring L3 without linked validation and conformance records is a VAL-16 failure.** Conformance to AAP does not establish legal, regulatory, security, or organizational certification.

## 12. Deprecation, Supersession, and Change Management

When an artifact becomes obsolete: retain its identifier and historical record; set lifecycle state to DEPRECATED, SUPERSEDED, or ARCHIVED; record reason and effective date; identify the successor when one exists; preserve the relationship to the prior revision; review dependent annotations and references; revalidate affected claims and evidence for applicability.

A superseding artifact MUST NOT silently inherit approvals, evidence, or verification results from its predecessor. Changes to the AAP specification itself MUST be versioned under §7.2 and MUST preserve the V1.0, V1.1, V1.2, and V1.2.1 baselines and revision history.

## 13. Implementation and Adoption

AAP MAY be implemented in Markdown and structured documentation, issue and project tracking platforms, source-code repositories, research and experimentation systems, quality-assurance and audit systems, compliance and governance environments, knowledge graphs and metadata registries, and AI-agent orchestration systems.

Adoption SHOULD proceed incrementally: define namespaces and authoritative sources; select an initial artifact set; implement L1 records and validation; introduce L2 evidence and relationship tracing; introduce L3 governance and decision controls; automate repeatable checks including negative tests; evaluate cross-domain applicability; review and evolve local profiles without weakening core requirements.

## 14. Expected Outcomes

A properly implemented AAP should improve information discovery and navigation; consistency across documents and systems; requirements-to-implementation-to-evidence traceability; revision and provenance management; source authority and conflict visibility; ownership and decision accountability; audit readiness and historical continuity; collaboration between humans and automated systems; and maintainability of interconnected information. These are intended benefits, not guaranteed outcomes.

## 15. Limitations and Non-Guarantees

AAP does not independently guarantee correctness of source material; authenticity or completeness of evidence; quality or correctness of implementation; independence or competence of reviewers; security or access-control enforcement; legal or regulatory compliance; accuracy of automated classification; or approval, deployment, operational readiness, or production authorization.

## 16. Revision Record and Review Traceability

### 16.1 Baseline

AAP V1.0 established the initial five-layer conceptual architecture. V1.1 converted principles into normative requirements and added the record model, VAL-01–VAL-17, L1–L3 conformance, and supersession rules. V1.2 corrected V1.1's eight implementation-level inconsistencies and added claim-lifecycle separation, persistence classification, `criterion_ref`, negative-test requirements, and test-case mapping. V1.2.1 corrected V1.2's nine consistency findings and added the reference-object structure, level field mapping, and supersession authority.

### 16.2 V1.1 revision basis (historical)

See V1.1. Correction retained from V1.2: nine of ten V1.0 findings were fully incorporated in V1.1; the schema-authority finding was declared only.

### 16.3 V1.2 revision basis (historical)

See V1.2 §16.3.

### 16.4 V1.2.1 revision basis (historical)

See V1.2.1 §16.4.

### 16.5 V1.2.2 revision basis

| V1.2.1 review finding | V1.2.2 disposition |
|---|---|
| Critical: `revision` conditional vs MUST at L2/L3 | Reconciled: §7.1 now states "MUST at L2 and L3; at L1, MUST when revision-sensitive"; §11.1 aligned |
| Critical: evidence object lacks artifact/revision | `artifact_ref` and `applicable_revision` added as mandatory evidence members (§5.4.1, §7.1.1); VAL-08 updated; negative tests TC-08N2/N3 |
| Critical: §16.5 review records violate own rule | Relabeled as incomplete provenance entries (§16.6) |
| High: §7.2 supersession excludes §7.1.1 | §7.2 now supersedes both §7.1 and §7.1.1 |
| High: source authority representation undefined | Added §5.3.3 and `authority` / `authority_declaration_ref` to source object; VAL-03 updated; TC-03N3/N4 |
| High: VAL-16 malformed reference-object tests missing | Added TC-16N4 (malformed validation_refs) and TC-16N5 (malformed conformance_assessment_ref) |
| High: VAL-09 mandatory provenance subset undefined | Added §5.4.1 mandatory provenance table; VAL-09 references it; TC-09N1–N5 |
| Medium: each negative condition needs own test ID | §10.1 and §10.2 expanded to individual test IDs |
| Medium: `criterion_ref` condition not repeated in §11.1 | Exact condition repeated in all three columns |

### 16.6 Review provenance entries (incomplete)

Review records are inputs, not approvals. A **completed review record** MUST contain reviewer identity or role, review date, artifact reference, and scope reviewed. A provenance entry with one or more of these fields missing is an **incomplete provenance entry**, MUST be labeled as such, and MUST NOT be cited as evidence of review, independence, or acceptance. Vendor or tool names MUST NOT be asserted without a verifiable record reference.

| Entry ID | Type | Reviewer (identity/role) | Date | Scope reviewed | Artifact reference | Status |
|---|---|---|---|---|---|---|
| REV-001 | Incomplete provenance entry | **Missing** | 2026-12-16 | V1.0 review (10 findings) | **Missing** | Incomplete — not a completed review record |
| REV-002 | Incomplete provenance entry | **Missing** | 2026-12-16 | V1.1 review (8 findings) | **Missing** | Incomplete — not a completed review record |
| REV-003 | Incomplete provenance entry | **Missing** | 2026-12-16 | V1.2 consistency review (9 findings) | **Missing** | Incomplete — not a completed review record |
| REV-004 | Incomplete provenance entry | **Missing** | 2026-12-16 | V1.2.1 consistency review (9 findings) | **Missing** | Incomplete — not a completed review record |

V1.2.2's corrections derive from these entries as review input only. They do not constitute independent review, acceptance, or approval of V1.2.2. Attribution remains open until a verifiable reference is recorded.

## 17. Document Metadata

| Metadata | Value |
|---|---|
| Document ID | AAP-GEN-001 |
| Standard name | Annotation Architecture Process |
| Version | 1.2.2 |
| Scope | General-purpose |
| Document type | Architecture and operational process specification |
| Revision relationship | Normative consistency corrections to V1.2.1; historical baselines V1.0–V1.2.1 |
| Review basis | Incomplete provenance entries REV-001–REV-004 (§16.6); attribution unverified |
| Schema status | §§7.1 and 7.1.1 normative; formal JSON Schema not yet published |
| Validation status | VAL-01–VAL-17 normative; test mapping normative (§10.2); executable validator not supplied |
| Conformance model | L1 — Identifiable; L2 — Traceable; L3 — Governed |
| Implementation status | Technology-neutral; implementation not prescribed |
| Approval | Subject to adopting organization |
| Authorization | No implied certification, approval, deployment, or operational authorization |
| Revision policy | Versioned changes with preserved history |

**End of Document — AAP V1.2.2**

---

## Acceptance gates at V1.2.2

| # | Gate | Status |
|---|---|---|
| 1 | `revision` reconciled across §7.1 and §11.1 | ✅ |
| 2 | Evidence-to-artifact and evidence-to-revision explicit | ✅ `artifact_ref`, `applicable_revision`; VAL-08; TC-08N2/N3 |
| 3 | Incomplete review-provenance entries distinguished from completed review records | ✅ §16.6 |
| 4 | Supersession rule covers §7.1 and §7.1.1 | ✅ §7.2 |
| 5 | Source-authority representation defined | ✅ §5.3.3; VAL-03; TC-03N3/N4 |
| 6 | VAL-09 mandatory provenance testable | ✅ §5.4.1; TC-09N1–N5 |
| 7 | VAL-16 malformed reference-object tests | ✅ TC-16N4/N5 |
| 8 | Every negative condition has an identifiable test ID | ✅ §§10.1, 10.2 |
| 9 | `criterion_ref` condition repeated in §11.1 | ✅ all columns |
| 10 | Historical baselines preserved | ✅ V1.0–V1.2.1 |
| 11 | Review provenance verified | ⚠️ **Open** — entries explicitly incomplete; no completed review record exists |
| 12 | Executable validator | ⚠️ **Pending** — technical package deliverable |

**Freeze recommendation:** V1.2.2 is internally consistent and can be **frozen as the specification baseline for the technical package**. Gate 11 remains a provenance disclosure issue, not a specification-consistency issue: no conformance or "independently reviewed" claim may be made until a completed review record exists. Gate 12 is by design a separate milestone.

**Next deliverable:** Technical package against frozen V1.2.2 — formal JSON Schema (superseding §§7.1/7.1.1 per §7.2), YAML examples and canonical fixtures, relationship registry, executable positive/negative test cases TC-01P/N through TC-17P/N with individual negative IDs, L1–L3 assessment checklist, and validator execution report.

**Milestone distinction retained:** complete specification (V1.2.2) ≠ published schema ≠ passing validator suite ≠ independently assessed conformance.
