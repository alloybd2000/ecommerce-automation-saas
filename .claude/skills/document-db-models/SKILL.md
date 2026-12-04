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
4. Write `docs/models.md` (or the location the user names).

## Format per model
- **Name / table** and definition file
- **Purpose**: 1-3 sentences
- **Fields**: name, type, constraints, meaning
- **Relationships**: target, type, delete behavior
- **Use cases**: operation (create/read/update/delete), business action, file and function
- **Notes**: indexes, hooks, soft deletes, open questions

## Check
Confirm every model found in step 1 is documented and every file reference exists.
