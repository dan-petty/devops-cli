# Design

## Decisions

- Make `template_row` own each file in `baseline.files`: both absent paths (`add <path>`) and differing default-branch paths (`update <path>`) are written on `TEMPLATE_BRANCH`, and `template_row` returns an empty kept tuple `()`.
- Trigger template branch creation and draft PR opening whenever `target_paths` (`[*missing, *differing]`) is non-empty, even when `missing` is empty.
- Repository facts such as scopes and release type continue to flow through `.copier-answers.yml` (#7309), so overwriting `.github/labels.yml` with the rendered template preserves repository scopes while giving Copier an identical v1 base for future updates.

## Rejected alternatives

- Keeping repository files untouched on disk: Copier still treats them as template files once `.copier-answers.yml` exists, producing conflict markers on `copier update`.
- Skipping kept files in `.copier-answers.yml`: Copier has no per-file skip directive that avoids 3-way update merges on template files.
