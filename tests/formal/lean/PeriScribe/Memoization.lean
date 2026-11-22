namespace PeriScribe.Memoization

/-- Each cached value must equal the result of deriving it from its complete key. -/
def Valid (derive : Key → Value) (memo : Key → Option Value) : Prop :=
  ∀ key value, memo key = some value → value = derive key

def result (derive : Key → Value) (memo : Key → Option Value) (key : Key) : Value :=
  match memo key with
  | some value => value
  | none => derive key

def remember [DecidableEq Key] (memo : Key → Option Value) (key : Key) (value : Value) :
    Key → Option Value :=
  fun query => if query = key then some value else memo query

theorem result_equals_derivation (derive : Key → Value) (memo : Key → Option Value)
    (valid : Valid derive memo) (key : Key) : result derive memo key = derive key := by
  cases cached : memo key with
  | none => simp [result, cached]
  | some value => simpa [result, cached] using valid key value cached

theorem remember_derived [DecidableEq Key] (derive : Key → Value)
    (memo : Key → Option Value) (valid : Valid derive memo) (key : Key) :
    Valid derive (remember memo key (derive key)) := by
  intro query value retained
  by_cases same : query = key
  · subst query
    simpa [remember, eq_comm] using retained
  · exact valid query value (by simpa [remember, same] using retained)

end PeriScribe.Memoization
