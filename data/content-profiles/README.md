# Content writing profiles

Reviewed writing profiles live in this folder as `*.profile.md` files. The campaign planner loads all matching profiles in alphabetical order for each run. Add or edit a profile here and the Docker app will use it on the next campaign without a rebuild or restart.

To adapt a separately installed SEO/content skill, distill and review its writing rules into a profile file here; do not drop a full executable skill package into this directory. Profile text is sent to CKEY as part of each campaign-planning request, so do not store secrets, personal data, or private client instructions here.
