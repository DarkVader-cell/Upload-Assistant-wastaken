# Release-group metadata lookup order

`DEFAULT.release_group_metadata_order` optionally prefers tracker metadata lookups for
specific source release groups. The preferred trackers are tried first, followed by
the normal configured fallback order.

```python
"release_group_metadata_order": {
    "Kitsune": ["AITHER"],
},
```

Group names are matched case-insensitively with leading hyphens ignored. Tracker
names use the same canonical names and aliases as `--trackers` (for example,
`AITHER`). Duplicate, unknown, disabled, or unconfigured providers are ignored.
The normal order is retained for every provider not selected by the preference,
so an unavailable Aither falls through normally.

This setting affects only filename-based fallback metadata searches when no
explicit tracker torrent ID is present. Searches driven by explicit IDs or
`--tracker-id` keep their existing behavior; a configured group preference never
overrides a manually supplied ID. The Web UI configuration endpoint preserves and displays saved mapping entries
(the generic mapping editor represents them as child rows). If no entries exist,
add the mapping to `DEFAULT` in `config.py` first; the example config documents
the shape. Config bundles carry it as a `DEFAULT` setting.
