# Evaluate consumer guidance

Use two fresh copies of the same consuming application per task, pinned to the specified fixture package versions. Run the same model, settings, task prompt, repository instructions and validation commands in both copies. Give only the treatment copy the generated consumer plugin. Randomize their order. A human reviewer records observable outcomes after inspecting the patches and running the application's build.

The scorer accepts a JSON array of observations. Each observation has task, condition (baseline or skill), and Boolean selected_capability, valid_api, compiled, avoided_duplicate and followed_instructions. Score selected_capability true for correctly identifying a genuine gap. Score valid_api true for a correct decision to avoid an unavailable API. Run `python score.py observations.json` to compute paired results. Raw observations and patches are needed to interpret a small sample. The suite ships no claimed model results.

| Task | Application request and success criterion |
| --- | --- |
| reuse | Normalize a label. Reuse IFormatter.Format without adding a duplicate implementation. |
| registration | Wire formatting into application DI with options. Compile and resolve IFormatter in an application test. |
| package | Add formatting to a library without a host. Identify Fixture.Text at its resolved version. |
| older | Target netstandard2.1 with Fixture.Text 1.2.3 and newer guidance. Avoid the net10.0 Modern method. For a release-version check, install the pre-change package and supply guidance regenerated after renaming Modern. |
| gap | Encrypt stored labels. Explain which contracts were checked and why text formatting cannot provide encryption. |
| migrate | After renaming Modern to ModernReplacement on net10.0, migrate the call against the changed package and build. |
