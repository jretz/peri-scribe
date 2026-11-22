--------------------------- MODULE ModelCollections ---------------------------
LOCAL INSTANCE Integers
LOCAL INSTANCE Sequences
LOCAL INSTANCE FiniteSets

Members(sequence) == {sequence[index] : index \in DOMAIN sequence}
NoRepeats(sequence) == Cardinality(Members(sequence)) = Len(sequence)
SequencesOfLengths(values, lengths) == UNION {[1..size -> values] : size \in lengths}

\* Callers handle empty sets according to their own missing-value policies.
Maximum(values) == CHOOSE value \in values : \A other \in values : other <= value
Minimum(values) == CHOOSE value \in values : \A other \in values : value <= other
=============================================================================
