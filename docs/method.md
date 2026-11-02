# Evidence-state-guided diagnostic method

**English** | [简体中文](method.zh-CN.md) · [Project overview](../README.md)

This guide explains three mechanisms in the current implementation and points to the code behind them. The diagnostic state contains physical context, evidence records, and competing hypotheses. The controller also maintains action history and the remaining investigation budget.

## Context construction

[![Evidence-state-guided context construction and updates](images/diagnostic-context.png)](images/diagnostic-context.png)

*Fig. 3. Decision input assembly and updates after analytical results or execution feedback.*

The system instructions remain fixed within a run. A frozen snapshot preserves the initial facts, history records prior requests and observations, and a dynamic tail presents the current evidence digest, candidate state, budget, and conditional guidance. Eligible older history entries can be compacted while stored evidence remains available.

Method-aware summaries select relevant fields rather than placing complete numerical arrays in the model input. Evidence lookup and spectrum inspection can revisit persisted results. A missing peak in a compressed or top-amplitude list does not establish that the component is absent from the stored spectrum.

Implementation: [controller](../agents/agentic_controller.py), [blackboard summary](../agents/_blackboard_summary.py), and [diagnostic state](../blackboard/).

## Governed execution and feedback

[![Parameter construction, validation, execution, and feedback](images/governed-execution.png)](images/governed-execution.png)

*Fig. 4. A proposed analysis becomes a checked plan and actual invocation; different outcomes inform subsequent decisions.*

The parameter builder resolves signal selection, bands, segments, and theoretical references. The controller checks the constructed plan before dispatch. Explicit settings, deterministic companion bands, and execution-time fallbacks can affect the actual invocation, so the recorded parameters and returned evidence matter alongside the request.

Rejection and missing prerequisites can motivate a corrected request or another applicable method. Partial multiband success retains successful outputs. Read-only inspection extends the history without creating a new measurement or directly changing hypothesis support. Execution errors are applicability or processing feedback, not negative fault observations.

Implementation: [parameter agent](../agents/parameter_agent.py), [parameterization](../parameterization/), [signal agent](../agents/signal_agent.py), [skills](../skills/), and [numerical algorithms](../dsp/).

## Hypothesis revision and qualified termination

[![Evidence aggregation, interpretation adjustments, and finalization checks](images/hypothesis-revision.png)](images/hypothesis-revision.png)

*Fig. 5. Deterministic support, bounded interpretation revisions, confidence assessment, and termination pathways.*

Evidence attribution can connect one observation to multiple hypotheses when physical signatures are nonunique. Deterministic aggregation fingerprints duplicate contributions and limits related modulation support. Contradictions, coverage gaps, and localization indicators affect support and confidence. Bounded LLM adjustments retain a rationale and source anchors; these adjustments represent interpretation rather than a new measurement.

Support indices are not calibrated probabilities. Confidence also depends on evidence domains and consistency checks, while severity is a separate assessment. A report must exist before finalization, and checks can reject incompatible conclusions or require acknowledged ambiguity and follow-up. Declared discriminating-evidence identifiers do not by themselves prove discrimination, and not every audit warning blocks release. Budget exhaustion and unrecovered failures may stop an investigation without acceptance.

The recorded cases expose a remaining limitation: a model can recognize that an output is uninformative while positive support remains in the state. Traceability enables this discrepancy to be reviewed; it does not guarantee correct numerical attribution or narrative conclusions.

Implementation: [evidence and hypothesis reasoning](../reasoning/), [controller](../agents/agentic_controller.py), [report agent](../agents/report_agent.py), and [report validation and rendering](../report/).

## Follow an actual investigation

Start with [GPT 6 / S18 and the other selected reports](../README.md#representative-investigations). The S18 walkthrough connects the high-band envelope request, actual multiband execution, persisted evidence, a truncated prompt summary, and the subsequent evidence lookup. These historical exports retain limitations and review states; report generation is distinct from accepted finalization.

The figures retain their original English labels and can be opened at full resolution. Their source is identified in the [current release and related publication](../README.md#current-release-and-related-publication) section. See the [implementation guide (Chinese)](architecture.md) for storage and extension details.
