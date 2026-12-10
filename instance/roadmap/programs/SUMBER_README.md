# Fasilkom UI Curriculum Dataset
Four program curricula captured from course.csui.dev. 201 program-course records, 139 distinct course codes, 222 direct edges, 355 indirect pairs.

## Files
- master_curriculum.json: complete per-program records and code index
- course_catalog.json: code-to-program variants index (not equivalence)
- curriculum_mapping.json: per-program semester/requirement mappings
- validation_report.md: checks and limitations
- CS/, IS/, AI/, CS_KKI/: original extracted JSON, course CSV, edge CSV.

## Use
Use `(program, code)` as a composite key. Graph direction is prerequisite -> target. JSON edges are direct edges; CSV edge files contain direct and indirect pairs. Indirect links have shortest path distance >=2. Soft relations count toward reachability, but their eligibility semantics are not verified. Do not use reachability as eligibility. Credit and semester requirements are separate, and missing fields mean not stated. Treat CS_KKI partner period as a separate informational section, not empty semesters with zero degree requirements.

The master adds uniform derived hard/soft fields where absent; the per-program originals retain the previous schemas. No program-specific credit, course name, or academic content is overwritten. HAR hashes and public source asset paths are in the metadata; raw HAR files are intentionally not redistributed because they can contain browser telemetry or session details. Source content is not independently verified against official UI curriculum. Check permissions before public redistribution.
