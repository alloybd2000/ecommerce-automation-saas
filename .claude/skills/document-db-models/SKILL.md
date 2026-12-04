---
name: document-db-models
description: "Use to document database models only: each model's purpose, fields, relationships and where and how the code uses it."
---

# Document database models

Scope: database models and their use cases only. Do not document unrelated code.

## Steps
1. Find all model definitions (ORM classes, schema files, migrations). List them first.
2. For each model, search the whole codebase for references: queries, creates, updates, deletes, relations, serializers, services, jobs, raw SQL using the table name.
3. Base purpose and use cases on that evidence. If purpose is inferred, label it "Inferred". If no usage is found, say so; do not invent one.
4. Write the documentation using the output layout below, under `docs/models/` (or the location the user names).

## Output layout
- One file per model, named after the model in kebab-case (`order-item.md`).
- Group files into subfolders when applicable, following the project's own modules, apps or schemas. If there is no clear grouping, keep them flat. Do not invent categories.
- `README.md` sits at the root of the output folder, outside the subfolders. It is the index only: every model, grouped by subfolder, with a relative link and a one-line purpose.
- In model files, link related models with relative links.
- When updating, edit existing files, add new models, report files whose model no longer exists (do not delete without asking), and refresh the index.

```
docs/models/
  README.md
  accounts/
    user.md
  orders/
    order.md
    order-item.md
```

## Format per model
- **Name / table** and definition file
- **Purpose**: 1-3 sentences
- **Fields**: name, type, constraints, meaning
- **Relationships**: target, type, delete behavior
- **Use cases**: operation (create/read/update/delete), business action, file and function
- **Notes**: indexes, hooks, soft deletes, open questions

## Check
Confirm every model found in step 1 has exactly one file and one index entry, all links resolve, and every code file reference exists.
