`solveset` raises `NotImplementedError` instead of returning `ConditionSet`
The problem is
```julia
In [10]: Eq(n*cos(n) - 3*sin(n), 0).as_set()                                                                                                                  
---------------------------------------------------------------------------
NotImplementedError
```
Here `solveset` raises `NotImplementedError` but probably a `ConditionSet` should be returned by `solveset` instead. The obvious result of `as_set()` here is
```julia
In [11]: ConditionSet(n, Eq(n*cos(n) - 3*sin(n), 0), Reals)                                                                                                   
Out[11]: {n | n ∊ ℝ ∧ n⋅cos(n) - 3⋅sin(n) = 0}
```

_Originally posted by @oscarbenjamin in https://github.com/sympy/sympy/pull/17771_

Hints from the issue discussion:

this is currently blocking #17771 
I think that this can fix it:
```diff
diff --git a/sympy/core/relational.py b/sympy/core/relational.py
index f4ede7de61..5232a277c8 100644
--- a/sympy/core/relational.py
+++ b/sympy/core/relational.py
@@ -379,11 +379,18 @@ def __nonzero__(self):
 
     def _eval_as_set(self):
         # self is univariate and periodicity(self, x) in (0, None)
+        from sympy.sets.conditionset import ConditionSet
         from sympy.solvers.inequalities import solve_univariate_inequality
         syms = self.free_symbols
         assert len(syms) == 1
         x = syms.pop()
-        return solve_univariate_inequality(self, x, relational=False)
+        try:
+            xset = solve_univariate_inequality(self, x, relational=False)
+        except NotImplementedError:
+            # solve_univariate_inequality raises NotImplementedError for
+            # unsolvable equations/inequalities.
+            xset = ConditionSet(x, self, S.Reals)
+        return xset
 
     @property
     def binary_symbols(self):
```
I am working on it.
