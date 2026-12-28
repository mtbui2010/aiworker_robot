# A results folder, not the optional "bottleneck" package that pandas looks for: scripts with dissect/ on sys.path
# would otherwise pick this folder up as a namespace package and crash.
raise ImportError('dissect/bottleneck is a results folder, not the bottleneck package')
