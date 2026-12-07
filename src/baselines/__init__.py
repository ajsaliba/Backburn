"""DOCTRINE: the rule baselines. Importing this package registers every baseline in `src.policies.POLICIES` (D164).

A new baseline = a new module with `@register("name")` on its policy function + one import line below.
The order of the imports is the order of the baselines in tables and menus, so the import sorter is off here.
"""

# isort: off
from src.baselines import simple  # noqa: F401  baselines 1-3: do_nothing, random, nearest
from src.baselines import line_ahead  # noqa: F401  baseline 4 (builds on the helpers of `simple`)
from src.baselines import _strategies  # noqa: F401  abstract-MDP strategies nearest_air / nearest_ground (D224)
from src.baselines import _doctrine  # noqa: F401  doctrine: nearest + new-fire engine + village guard (D233)
# isort: on
