import Std

/-!
Snapshot contract of jev_router.apply_nli and the dispatch gates after Session.ask.
The catalog, family memberships, expected labels, and candidate scores are fixed
for one turn. A strict maximum is represented by its score occurring once.
-/

namespace McpToolcallLab

abbrev Tool := Nat
abbrev Family := Option Nat

structure Score where
  family : Family  -- none represents the "no tool" label
  value : Nat

structure RoutingSnapshot where
  prior : List Tool
  catalog : List Tool
  inFamily : Nat → Tool → Bool
  configuredFamilies : List Nat
  unit : Nat
  scores : List Score

def expectedLabels (snapshot : RoutingSnapshot) : List Family :=
  let active := snapshot.configuredFamilies.filter (fun family => snapshot.catalog.any (snapshot.inFamily family))
  if active.isEmpty then [] else active.map some ++ [none]

def validScores (snapshot : RoutingSnapshot) : Bool :=
  !snapshot.scores.isEmpty &&
    (expectedLabels snapshot).all (fun label => snapshot.scores.any (fun score => score.family == label)) &&
    snapshot.scores.all (fun score =>
      (expectedLabels snapshot).contains score.family && decide (score.value ≤ snapshot.unit))

def qualifies (snapshot : RoutingSnapshot) (candidate : Score) : Bool :=
  candidate.family.isSome &&
    decide (snapshot.unit ≤ 2 * candidate.value) &&
    snapshot.scores.all (fun score => decide (score.value ≤ candidate.value)) &&
    (snapshot.scores.countP (fun score => score.value == candidate.value) == 1)

def accepted (snapshot : RoutingSnapshot) : Option Score :=
  if snapshot.prior.isEmpty && validScores snapshot then
    snapshot.scores.find? (qualifies snapshot)
  else
    none

def offered (snapshot : RoutingSnapshot) : List Tool :=
  match (accepted snapshot).bind (·.family) with
  | none => snapshot.prior
  | some family => snapshot.catalog.filter (snapshot.inFamily family)

def dispatchAllowed (catalog offered : List Tool) (tool : Tool)
    (remaining argumentsValid : Bool) : Bool :=
  offered.contains tool && remaining && catalog.contains tool && argumentsValid

/-- The judge can only fill an empty candidate list. -/
theorem existing_candidates_preserved (snapshot : RoutingSnapshot)
    (nonempty : snapshot.prior ≠ []) : offered snapshot = snapshot.prior := by
  cases h : snapshot.prior with
  | nil => exact (nonempty h).elim
  | cons tool rest => simp [offered, accepted, h]

/-- Missing, unexpected, or out-of-range scores preserve the existing route. -/
theorem invalid_scores_preserve_route (snapshot : RoutingSnapshot)
    (invalid : validScores snapshot = false) : offered snapshot = snapshot.prior := by
  simp [offered, accepted, invalid]

private theorem accepted_from_scores (snapshot : RoutingSnapshot) (candidate : Score)
    (selected : accepted snapshot = some candidate) :
    snapshot.scores.find? (qualifies snapshot) = some candidate := by
  unfold accepted at selected
  split at selected
  · exact selected
  · simp at selected

/-- Acceptance requires a complete, in-range score mapping. -/
theorem accepted_scores_valid (snapshot : RoutingSnapshot) (candidate : Score)
    (selected : accepted snapshot = some candidate) : validScores snapshot = true := by
  unfold accepted at selected
  split at selected
  next gate =>
    simp only [Bool.and_eq_true] at gate
    exact gate.2
  next => simp at selected

/-- Acceptance requires a scored, nonempty family with a unique maximum of at least one half. -/
theorem accepted_unique_winner (snapshot : RoutingSnapshot) (candidate : Score)
    (selected : accepted snapshot = some candidate) :
    candidate ∈ snapshot.scores ∧ candidate.family.isSome = true ∧
      snapshot.unit ≤ 2 * candidate.value ∧
      (∀ score ∈ snapshot.scores, score.value ≤ candidate.value) ∧
      snapshot.scores.countP (fun score => score.value == candidate.value) = 1 := by
  have found := accepted_from_scores snapshot candidate selected
  have qualified := List.find?_some found
  simp only [qualifies, Bool.and_eq_true, decide_eq_true_eq, List.all_eq_true, beq_iff_eq] at qualified
  exact ⟨List.mem_of_find?_eq_some found, qualified.1.1.1, qualified.1.1.2,
    qualified.1.2, qualified.2⟩

/-- If every score fails the eligibility rule, the original route is preserved. -/
theorem no_qualified_score_preserves_route (snapshot : RoutingSnapshot)
    (ineligible : ∀ score ∈ snapshot.scores, qualifies snapshot score = false) :
    offered snapshot = snapshot.prior := by
  cases selected : accepted snapshot with
  | none => simp [offered, selected]
  | some candidate =>
    have found := accepted_from_scores snapshot candidate selected
    have qualified := List.find?_some found
    rw [ineligible candidate (List.mem_of_find?_eq_some found)] at qualified
    contradiction

/-- An eligible score suffices for acceptance when the keyword route has no candidate. -/
theorem qualified_score_enables_selection (snapshot : RoutingSnapshot) (candidate : Score)
    (empty : snapshot.prior = []) (valid : validScores snapshot = true)
    (present : candidate ∈ snapshot.scores) (qualified : qualifies snapshot candidate = true) :
    ∃ chosen, accepted snapshot = some chosen := by
  cases found : snapshot.scores.find? (qualifies snapshot) with
  | none =>
    have rejected := List.find?_eq_none.mp found candidate present
    simp [qualified] at rejected
  | some chosen => exact ⟨chosen, by simp [accepted, empty, valid, found]⟩

/-- An accepted family has at least one tool in the catalog snapshot. -/
theorem accepted_family_has_registered_tool (snapshot : RoutingSnapshot) (candidate : Score) (family : Nat)
    (selected : accepted snapshot = some candidate) (classified : candidate.family = some family) :
    ∃ tool ∈ snapshot.catalog, snapshot.inFamily family tool = true := by
  have valid := accepted_scores_valid snapshot candidate selected
  simp only [validScores, Bool.and_eq_true, List.all_eq_true] at valid
  have recorded := valid.2 candidate (accepted_unique_winner snapshot candidate selected).1
  simp only [List.contains_iff_mem, classified] at recorded
  have label := recorded.1
  dsimp only [expectedLabels] at label
  split at label
  · simp at label
  · rw [List.mem_append] at label
    rcases label with mapped | absent
    · rcases List.mem_map.mp mapped with ⟨activeFamily, active, same⟩
      cases same
      exact List.any_eq_true.mp (List.mem_filter.mp active).2
    · simp at absent

/-- Model-selected tools belong to the frozen catalog and to the accepted family. -/
theorem offered_tools_registered (snapshot : RoutingSnapshot) (candidate : Score) (family : Nat)
    (selected : accepted snapshot = some candidate) (classified : candidate.family = some family)
    (tool : Tool) (listed : tool ∈ offered snapshot) :
    tool ∈ snapshot.catalog ∧ snapshot.inFamily family tool = true := by
  simpa [offered, selected, classified] using listed

/-- A successful model dispatch needs an offered, registered tool and both execution guards. -/
theorem dispatch_requires_guards (catalog offered : List Tool) (tool : Tool)
    (remaining argumentsValid : Bool)
    (allowed : dispatchAllowed catalog offered tool remaining argumentsValid = true) :
    tool ∈ offered ∧ tool ∈ catalog ∧ remaining = true ∧ argumentsValid = true := by
  simp only [dispatchAllowed, Bool.and_eq_true, List.contains_iff_mem] at allowed
  exact ⟨allowed.1.1.1, allowed.1.2, allowed.1.1.2, allowed.2⟩

end McpToolcallLab
