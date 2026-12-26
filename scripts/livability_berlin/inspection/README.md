# Inspection scripts (Steps 2-3) - diagnostic only

These scripts are diagnostic and inspection scripts. They are **not part of the analytical pipeline**: they write
no project datasets, and none of the results depend on them. They are kept because they record the checks that
informed decisions in Steps 2-3, such as the boundary choice, the apartment tag counts and the review of small
footprints.

Like the acquisition scripts, they were run from a temporary working folder and copied unchanged. Each copy was
compared byte for byte (`cmp`) and by MD5 checksum with the original.

| Script | MD5 | Purpose |
|---|---|---|
| `verify_env.py` | `c08e55ceaa3e459c3efadbceff9785d3` | Check the Python environment and package versions |
| `step2_boundary_inspect.py` | `0f67e6ca28aa60ab097da4f9414ae4bf` | Inspect the geocoded Berlin boundary |
| `step2_parts.py` | `99a02817082bea1615294518d3c5afa3` | Inspect the parts of the boundary geometry |
| `step2_verify_saved.py` | `ba775af1db21b722346dec7b9576ee7c` | Re-read and verify the saved boundary; writes a preview image to the path given as its argument |
| `step3b_inspect.py` | `e517182e72532618c085f65c2ea3eaca` | Inspect the raw apartment download |
| `step3c_tag_counts.py` | `39e68ecb700269383c9f5a7cdc7a1567` | Count other residential building tags in Berlin via Overpass, to inform the `building=apartments` choice |
| `step3e_area_check.py` | `5a7eba73a53c0ee4ad336563d6ee3f47` | Check footprint areas (small-footprint review) |
