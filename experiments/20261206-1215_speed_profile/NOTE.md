profile.py was the first copy of speed_profile.py; its name shadows Python's own `profile`
module (torch imports cProfile), so it cannot run. Kept, not deleted (fallback rule). Use speed_profile.py.
