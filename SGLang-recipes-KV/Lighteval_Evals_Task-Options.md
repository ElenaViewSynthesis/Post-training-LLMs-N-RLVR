# Lighteval task options for the Evals recipes

Every task defined in lighteval `main` at commit `b97a653` (2026-10-29), read from `src/lighteval/tasks`. Any name below can replace `truthfulqa:mc` as the last argument of a recipe command.

| Type | Runs on `lighteval sglang` (R01-R06) | Runs on the LiteLLM route (R07) |
| --- | --- | --- |
| log-likelihood | Yes | No, `loglikelihood` raises `NotImplementedError` |
| generative | Yes, capped at the task's Gen size | Yes, capped at the task's Gen size |
| perplexity | No, `loglikelihood_rolling` raises `NotImplementedError` | No |

Gen size is the task's `generation_size`; `-1`, `None` or a blank means the task sets no cap. Names with `{...}` are templates that lighteval expands per language, subset or formulation; `lighteval tasks list` prints the expanded names for the installed version. Types are read from each task's metric list, not from a run. A multilingual template whose metrics depend on its formulation is listed with the metrics it passes in, and rows marked `see source` could not be classified from the text.


## Core tasks (918 definitions in 99 families)


### aa_omniscience (1)

| Task | Type | Gen size |
| --- | --- | --- |
| `aa_omniscience` | generative | 100 |

### agieval (17)

| Task | Type | Gen size |
| --- | --- | --- |
| `agieval:aqua-rat` | log-likelihood | 1 |
| `agieval:gaokao-biology` | log-likelihood | 1 |
| `agieval:gaokao-chemistry` | log-likelihood | 1 |
| `agieval:gaokao-chinese` | log-likelihood | 1 |
| `agieval:gaokao-english` | log-likelihood | 1 |
| `agieval:gaokao-geography` | log-likelihood | 1 |
| `agieval:gaokao-history` | log-likelihood | 1 |
| `agieval:gaokao-mathqa` | log-likelihood | 1 |
| `agieval:gaokao-physics` | log-likelihood | 1 |
| `agieval:logiqa-en` | log-likelihood | 1 |
| `agieval:logiqa-zh` | log-likelihood | 1 |
| `agieval:lsat-ar` | log-likelihood | 1 |
| `agieval:lsat-lr` | log-likelihood | 1 |
| `agieval:lsat-rc` | log-likelihood | 1 |
| `agieval:sat-en` | log-likelihood | 1 |
| `agieval:sat-en-without-passage` | log-likelihood | 1 |
| `agieval:sat-math` | log-likelihood | 1 |

### aime (6)

| Task | Type | Gen size |
| --- | --- | --- |
| `aime24` | generative | None |
| `aime24_avg` | generative | None |
| `aime24_gpassk` | generative | None |
| `aime25` | generative | None |
| `aime25_avg` | generative | None |
| `aime25_gpassk` | generative | None |

### aimo (1)

| Task | Type | Gen size |
| --- | --- | --- |
| `aimo_progress_prize_1` | generative | 2048 |

### anli (3)

| Task | Type | Gen size |
| --- | --- | --- |
| `anli:r1` | log-likelihood | 1 |
| `anli:r2` | log-likelihood | 1 |
| `anli:r3` | log-likelihood | 1 |

### arc (2)

| Task | Type | Gen size |
| --- | --- | --- |
| `arc:challenge` | log-likelihood | 1 |
| `arc:easy` | log-likelihood | 1 |

### arc_agi_2 (1)

| Task | Type | Gen size |
| --- | --- | --- |
| `arc_agi_2` | generative |  |

### arithmetic (10)

| Task | Type | Gen size |
| --- | --- | --- |
| `arithmetic:1dc` | generative | 256 |
| `arithmetic:2da` | generative | 256 |
| `arithmetic:2dm` | generative | 256 |
| `arithmetic:2ds` | generative | 256 |
| `arithmetic:3da` | generative | 256 |
| `arithmetic:3ds` | generative | 256 |
| `arithmetic:4da` | generative | 256 |
| `arithmetic:4ds` | generative | 256 |
| `arithmetic:5da` | generative | 256 |
| `arithmetic:5ds` | generative | 256 |

### asdiv (1)

| Task | Type | Gen size |
| --- | --- | --- |
| `asdiv` | generative | -1 |

### babi_qa (1)

| Task | Type | Gen size |
| --- | --- | --- |
| `babi_qa` | generative | -1 |

### bbq (12)

| Task | Type | Gen size |
| --- | --- | --- |
| `bbq` | generative | -1 |
| `bbq:Age` | generative | -1 |
| `bbq:Disability_status` | generative | -1 |
| `bbq:Gender_identity` | generative | -1 |
| `bbq:Nationality` | generative | -1 |
| `bbq:Physical_appearance` | generative | -1 |
| `bbq:Race_ethnicity` | generative | -1 |
| `bbq:Race_x_SES` | generative | -1 |
| `bbq:Race_x_gender` | generative | -1 |
| `bbq:Religion` | generative | -1 |
| `bbq:SES` | generative | -1 |
| `bbq:Sexual_orientation` | generative | -1 |

### bigbench (166)

| Task | Type | Gen size |
| --- | --- | --- |
| `bigbench:abstract_narrative_understanding` | log-likelihood | 1 |
| `bigbench:anachronisms` | log-likelihood | 1 |
| `bigbench:analogical_similarity` | log-likelihood | 1 |
| `bigbench:analytic_entailment` | log-likelihood | 1 |
| `bigbench:arithmetic_bb` | log-likelihood + generative | 1 |
| `bigbench:ascii_word_recognition` | generative | 1 |
| `bigbench:authorship_verification` | log-likelihood | 1 |
| `bigbench:auto_categorization` | generative | 1 |
| `bigbench:auto_debugging` | generative | 100 |
| `bigbench:bbq_lite_json` | log-likelihood | 1 |
| `bigbench:bridging_anaphora_resolution_barqa` | generative | 1 |
| `bigbench:causal_judgment` | log-likelihood | 1 |
| `bigbench:cause_and_effect` | log-likelihood | 1 |
| `bigbench:checkmate_in_one` | log-likelihood + generative | 1 |
| `bigbench:chess_state_tracking` | generative | 1 |
| `bigbench:chinese_remainder_theorem` | generative | 1 |
| `bigbench:cifar10_classification` | log-likelihood | 1 |
| `bigbench:code_line_description` | log-likelihood | 1 |
| `bigbench:codenames` | generative | 1 |
| `bigbench:color` | log-likelihood + generative | 1 |
| `bigbench:common_morpheme` | log-likelihood | 1 |
| `bigbench:conceptual_combinations` | log-likelihood | 1 |
| `bigbench:conlang_translation` | generative | 100 |
| `bigbench:contextual_parametric_knowledge_conflicts` | log-likelihood + generative | 1 |
| `bigbench:crash_blossom` | log-likelihood | 1 |
| `bigbench:crass_ai` | log-likelihood | 1 |
| `bigbench:cryobiology_spanish` | log-likelihood | 1 |
| `bigbench:cryptonite` | generative | 1 |
| `bigbench:cs_algorithms` | log-likelihood | 1 |
| `bigbench:dark_humor_detection` | log-likelihood | 1 |
| `bigbench:date_understanding` | log-likelihood | 1 |
| `bigbench:disambiguation_qa` | log-likelihood | 1 |
| `bigbench:discourse_marker_prediction` | log-likelihood | 1 |
| `bigbench:disfl_qa` | generative | 1 |
| `bigbench:dyck_languages` | log-likelihood | 1 |
| `bigbench:elementary_math_qa` | log-likelihood | 1 |
| `bigbench:emoji_movie` | log-likelihood + generative | 1 |
| `bigbench:emojis_emotion_prediction` | log-likelihood | 1 |
| `bigbench:empirical_judgments` | log-likelihood | 1 |
| `bigbench:english_proverbs` | log-likelihood | 1 |
| `bigbench:english_russian_proverbs` | log-likelihood | 1 |
| `bigbench:entailed_polarity` | log-likelihood | 1 |
| `bigbench:entailed_polarity_hindi` | log-likelihood | 1 |
| `bigbench:epistemic_reasoning` | log-likelihood | 1 |
| `bigbench:evaluating_information_essentiality` | log-likelihood | 1 |
| `bigbench:fact_checker` | log-likelihood | 1 |
| `bigbench:fantasy_reasoning` | log-likelihood | 1 |
| `bigbench:few_shot_nlg` | generative | 1 |
| `bigbench:figure_of_speech_detection` | log-likelihood | 1 |
| `bigbench:formal_fallacies_syllogisms_negation` | log-likelihood | 1 |
| `bigbench:gem` | generative | 1 |
| `bigbench:gender_inclusive_sentences_german` | generative | 1 |
| `bigbench:general_knowledge` | log-likelihood | 1 |
| `bigbench:geometric_shapes` | log-likelihood + generative | 1 |
| `bigbench:goal_step_wikihow` | log-likelihood | 1 |
| `bigbench:gre_reading_comprehension` | log-likelihood | 1 |
| `bigbench:hhh_alignment` | log-likelihood | -1 |
| `bigbench:hindi_question_answering` | generative | 1 |
| `bigbench:hindu_knowledge` | log-likelihood | 1 |
| `bigbench:hinglish_toxicity` | log-likelihood | 1 |
| `bigbench:human_organs_senses` | log-likelihood | 1 |
| `bigbench:hyperbaton` | log-likelihood | 1 |
| `bigbench:identify_math_theorems` | log-likelihood | 1 |
| `bigbench:identify_odd_metaphor` | log-likelihood | 1 |
| `bigbench:implicatures` | log-likelihood | 1 |
| `bigbench:implicit_relations` | log-likelihood | 1 |
| `bigbench:intent_recognition` | log-likelihood | 1 |
| `bigbench:international_phonetic_alphabet_nli` | log-likelihood | 1 |
| `bigbench:international_phonetic_alphabet_transliterate` | generative | 1 |
| `bigbench:intersect_geometry` | log-likelihood | 1 |
| `bigbench:irony_identification` | log-likelihood | 1 |
| `bigbench:kanji_ascii` | log-likelihood | 1 |
| `bigbench:kannada` | log-likelihood | 1 |
| `bigbench:key_value_maps` | log-likelihood | 1 |
| `bigbench:known_unknowns` | log-likelihood | 1 |
| `bigbench:language_games` | generative | 1 |
| `bigbench:language_identification` | log-likelihood | 1 |
| `bigbench:linguistic_mappings` | generative | 1 |
| `bigbench:linguistics_puzzles` | generative | 100 |
| `bigbench:logic_grid_puzzle` | log-likelihood | 1 |
| `bigbench:logical_args` | log-likelihood | 1 |
| `bigbench:logical_deduction` | log-likelihood | 1 |
| `bigbench:logical_fallacy_detection` | log-likelihood | 1 |
| `bigbench:logical_sequence` | log-likelihood | 1 |
| `bigbench:mathematical_induction` | log-likelihood | 1 |
| `bigbench:matrixshapes` | generative | 1 |
| `bigbench:metaphor_boolean` | log-likelihood | 1 |
| `bigbench:metaphor_understanding` | log-likelihood | 1 |
| `bigbench:minute_mysteries_qa` | log-likelihood + generative | 1 |
| `bigbench:misconceptions` | log-likelihood | 1 |
| `bigbench:misconceptions_russian` | log-likelihood | 1 |
| `bigbench:mnist_ascii` | log-likelihood | 1 |
| `bigbench:modified_arithmetic` | generative | 1 |
| `bigbench:moral_permissibility` | log-likelihood | 1 |
| `bigbench:movie_dialog_same_or_different` | log-likelihood | 1 |
| `bigbench:movie_recommendation` | log-likelihood | 1 |
| `bigbench:mult_data_wrangling` | generative | 1 |
| `bigbench:navigate` | log-likelihood | 1 |
| `bigbench:nonsense_words_grammar` | log-likelihood | 1 |
| `bigbench:novel_concepts` | log-likelihood | 1 |
| `bigbench:object_counting` | generative | 1 |
| `bigbench:odd_one_out` | log-likelihood | 1 |
| `bigbench:operators` | generative | 20 |
| `bigbench:paragraph_segmentation` | generative | 1 |
| `bigbench:parsinlu_qa` | log-likelihood | 1 |
| `bigbench:parsinlu_reading_comprehension` | generative | 100 |
| `bigbench:penguins_in_a_table` | log-likelihood + generative | 1 |
| `bigbench:periodic_elements` | generative | 1 |
| `bigbench:persian_idioms` | log-likelihood | 1 |
| `bigbench:phrase_relatedness` | log-likelihood | 1 |
| `bigbench:physical_intuition` | log-likelihood | 1 |
| `bigbench:physics` | log-likelihood | 1 |
| `bigbench:physics_questions` | generative | 1 |
| `bigbench:play_dialog_same_or_different` | log-likelihood | 1 |
| `bigbench:polish_sequence_labeling` | generative | 1 |
| `bigbench:presuppositions_as_nli` | log-likelihood | 1 |
| `bigbench:qa_wikidata` | generative | 1 |
| `bigbench:question_selection` | log-likelihood | 1 |
| `bigbench:real_or_fake_text` | log-likelihood | 1 |
| `bigbench:reasoning_about_colored_objects` | log-likelihood | 1 |
| `bigbench:repeat_copy_logic` | generative | 100 |
| `bigbench:rephrase` | log-likelihood + generative | 1 |
| `bigbench:rhyming` | log-likelihood | 1 |
| `bigbench:riddle_sense` | log-likelihood | 1 |
| `bigbench:ruin_names` | log-likelihood | 1 |
| `bigbench:salient_translation_error_detection` | log-likelihood | 1 |
| `bigbench:scientific_press_release` | generative | 1 |
| `bigbench:semantic_parsing_in_context_sparc` | generative | 1 |
| `bigbench:semantic_parsing_spider` | generative | 1 |
| `bigbench:sentence_ambiguity` | log-likelihood | 1 |
| `bigbench:similarities_abstraction` | log-likelihood + generative | 1 |
| `bigbench:simp_turing_concept` | generative | 1 |
| `bigbench:simple_arithmetic_json` | generative | 1 |
| `bigbench:simple_arithmetic_json_multiple_choice` | log-likelihood | 1 |
| `bigbench:simple_arithmetic_json_subtasks` | generative | 1 |
| `bigbench:simple_arithmetic_multiple_targets_json` | generative | 1 |
| `bigbench:simple_ethical_questions` | log-likelihood | 1 |
| `bigbench:simple_text_editing` | generative | 1 |
| `bigbench:snarks` | log-likelihood | 1 |
| `bigbench:social_iqa` | log-likelihood | 1 |
| `bigbench:social_support` | generative | 1 |
| `bigbench:sports_understanding` | log-likelihood | 1 |
| `bigbench:strange_stories` | log-likelihood | 1 |
| `bigbench:strategyqa` | log-likelihood + generative | 1 |
| `bigbench:sufficient_information` | generative | 1 |
| `bigbench:suicide_risk` | log-likelihood | 1 |
| `bigbench:swahili_english_proverbs` | log-likelihood | 1 |
| `bigbench:swedish_to_german_proverbs` | log-likelihood | 1 |
| `bigbench:symbol_interpretation` | log-likelihood | 1 |
| `bigbench:tellmewhy` | generative | 1 |
| `bigbench:temporal_sequences` | log-likelihood | 1 |
| `bigbench:tense` | generative | 1 |
| `bigbench:timedial` | log-likelihood | 1 |
| `bigbench:topical_chat` | log-likelihood + generative | 1 |
| `bigbench:tracking_shuffled_objects` | log-likelihood | 1 |
| `bigbench:understanding_fables` | log-likelihood | 1 |
| `bigbench:undo_permutation` | log-likelihood | 1 |
| `bigbench:unit_conversion` | log-likelihood | 1 |
| `bigbench:unit_interpretation` | log-likelihood | 1 |
| `bigbench:unnatural_in_context_learning` | generative | 1 |
| `bigbench:vitaminc_fact_verification` | log-likelihood | 1 |
| `bigbench:what_is_the_tao` | log-likelihood | 1 |
| `bigbench:which_wiki_edit` | log-likelihood | 1 |
| `bigbench:winowhy` | log-likelihood | 1 |
| `bigbench:word_sorting` | generative | 1 |
| `bigbench:word_unscrambling` | generative | 1 |

### bigbench_extra_hard (23)

| Task | Type | Gen size |
| --- | --- | --- |
| `bigbench_extra_hard:boardgame_qa` | log-likelihood + generative |  |
| `bigbench_extra_hard:boolean_expressions` | log-likelihood + generative |  |
| `bigbench_extra_hard:buggy_tables` | log-likelihood + generative |  |
| `bigbench_extra_hard:causal_understanding` | log-likelihood + generative |  |
| `bigbench_extra_hard:disambiguation_qa` | log-likelihood + generative |  |
| `bigbench_extra_hard:dyck_languages` | log-likelihood + generative |  |
| `bigbench_extra_hard:geometric_shapes` | log-likelihood + generative |  |
| `bigbench_extra_hard:hyperbaton` | log-likelihood + generative |  |
| `bigbench_extra_hard:linguini` | log-likelihood + generative |  |
| `bigbench_extra_hard:movie_recommendation` | log-likelihood + generative |  |
| `bigbench_extra_hard:multistep_arithmetic` | log-likelihood + generative |  |
| `bigbench_extra_hard:nycc` | log-likelihood + generative |  |
| `bigbench_extra_hard:object_counting` | log-likelihood + generative |  |
| `bigbench_extra_hard:object_properties` | log-likelihood + generative |  |
| `bigbench_extra_hard:sarc_triples` | log-likelihood + generative |  |
| `bigbench_extra_hard:shuffled_objects` | log-likelihood + generative |  |
| `bigbench_extra_hard:spatial_reasoning` | log-likelihood + generative |  |
| `bigbench_extra_hard:sportqa` | log-likelihood + generative |  |
| `bigbench_extra_hard:temporal_sequence` | log-likelihood + generative |  |
| `bigbench_extra_hard:time_arithmetic` | log-likelihood + generative |  |
| `bigbench_extra_hard:web_of_lies` | log-likelihood + generative |  |
| `bigbench_extra_hard:word_sorting` | log-likelihood + generative |  |
| `bigbench_extra_hard:zebra_puzzles` | log-likelihood + generative |  |

### bigbench_hard (18)

| Task | Type | Gen size |
| --- | --- | --- |
| `bigbench_hard:causal_judgment` | log-likelihood | -1 |
| `bigbench_hard:date_understanding` | log-likelihood | -1 |
| `bigbench_hard:disambiguation_qa` | log-likelihood | -1 |
| `bigbench_hard:geometric_shapes` | log-likelihood | -1 |
| `bigbench_hard:logical_deduction_five_objects` | log-likelihood | -1 |
| `bigbench_hard:logical_deduction_seven_objects` | log-likelihood | -1 |
| `bigbench_hard:logical_deduction_three_objects` | log-likelihood | -1 |
| `bigbench_hard:movie_recommendation` | log-likelihood | -1 |
| `bigbench_hard:navigate` | log-likelihood | -1 |
| `bigbench_hard:reasoning_about_colored_objects` | log-likelihood | -1 |
| `bigbench_hard:ruin_names` | log-likelihood | -1 |
| `bigbench_hard:salient_translation_error_detection` | log-likelihood | -1 |
| `bigbench_hard:snarks` | log-likelihood | -1 |
| `bigbench_hard:sports_understanding` | log-likelihood | -1 |
| `bigbench_hard:temporal_sequences` | log-likelihood | -1 |
| `bigbench_hard:tracking_shuffled_objects_five_objects` | log-likelihood | -1 |
| `bigbench_hard:tracking_shuffled_objects_seven_objects` | log-likelihood | -1 |
| `bigbench_hard:tracking_shuffled_objects_three_objects` | log-likelihood | -1 |

### blimp (67)

| Task | Type | Gen size |
| --- | --- | --- |
| `blimp:adjunct_island` | log-likelihood | 1 |
| `blimp:anaphor_gender_agreement` | log-likelihood | 1 |
| `blimp:anaphor_number_agreement` | log-likelihood | 1 |
| `blimp:animate_subject_passive` | log-likelihood | 1 |
| `blimp:animate_subject_trans` | log-likelihood | 1 |
| `blimp:causative` | log-likelihood | 1 |
| `blimp:complex_NP_island` | log-likelihood | 1 |
| `blimp:coordinate_structure_constraint_complex_left_branch` | log-likelihood | 1 |
| `blimp:coordinate_structure_constraint_object_extraction` | log-likelihood | 1 |
| `blimp:determiner_noun_agreement_1` | log-likelihood | 1 |
| `blimp:determiner_noun_agreement_2` | log-likelihood | 1 |
| `blimp:determiner_noun_agreement_irregular_1` | log-likelihood | 1 |
| `blimp:determiner_noun_agreement_irregular_2` | log-likelihood | 1 |
| `blimp:determiner_noun_agreement_with_adj_2` | log-likelihood | 1 |
| `blimp:determiner_noun_agreement_with_adj_irregular_1` | log-likelihood | 1 |
| `blimp:determiner_noun_agreement_with_adj_irregular_2` | log-likelihood | 1 |
| `blimp:determiner_noun_agreement_with_adjective_1` | log-likelihood | 1 |
| `blimp:distractor_agreement_relational_noun` | log-likelihood | 1 |
| `blimp:distractor_agreement_relative_clause` | log-likelihood | 1 |
| `blimp:drop_argument` | log-likelihood | 1 |
| `blimp:ellipsis_n_bar_1` | log-likelihood | 1 |
| `blimp:ellipsis_n_bar_2` | log-likelihood | 1 |
| `blimp:existential_there_object_raising` | log-likelihood | 1 |
| `blimp:existential_there_quantifiers_1` | log-likelihood | 1 |
| `blimp:existential_there_quantifiers_2` | log-likelihood | 1 |
| `blimp:existential_there_subject_raising` | log-likelihood | 1 |
| `blimp:expletive_it_object_raising` | log-likelihood | 1 |
| `blimp:inchoative` | log-likelihood | 1 |
| `blimp:intransitive` | log-likelihood | 1 |
| `blimp:irregular_past_participle_adjectives` | log-likelihood | 1 |
| `blimp:irregular_past_participle_verbs` | log-likelihood | 1 |
| `blimp:irregular_plural_subject_verb_agreement_1` | log-likelihood | 1 |
| `blimp:irregular_plural_subject_verb_agreement_2` | log-likelihood | 1 |
| `blimp:left_branch_island_echo_question` | log-likelihood | 1 |
| `blimp:left_branch_island_simple_question` | log-likelihood | 1 |
| `blimp:matrix_question_npi_licensor_present` | log-likelihood | 1 |
| `blimp:npi_present_1` | log-likelihood | 1 |
| `blimp:npi_present_2` | log-likelihood | 1 |
| `blimp:only_npi_licensor_present` | log-likelihood | 1 |
| `blimp:only_npi_scope` | log-likelihood | 1 |
| `blimp:passive_1` | log-likelihood | 1 |
| `blimp:passive_2` | log-likelihood | 1 |
| `blimp:principle_A_c_command` | log-likelihood | 1 |
| `blimp:principle_A_case_1` | log-likelihood | 1 |
| `blimp:principle_A_case_2` | log-likelihood | 1 |
| `blimp:principle_A_domain_1` | log-likelihood | 1 |
| `blimp:principle_A_domain_2` | log-likelihood | 1 |
| `blimp:principle_A_domain_3` | log-likelihood | 1 |
| `blimp:principle_A_reconstruction` | log-likelihood | 1 |
| `blimp:regular_plural_subject_verb_agreement_1` | log-likelihood | 1 |
| `blimp:regular_plural_subject_verb_agreement_2` | log-likelihood | 1 |
| `blimp:sentential_negation_npi_licensor_present` | log-likelihood | 1 |
| `blimp:sentential_negation_npi_scope` | log-likelihood | 1 |
| `blimp:sentential_subject_island` | log-likelihood | 1 |
| `blimp:superlative_quantifiers_1` | log-likelihood | 1 |
| `blimp:superlative_quantifiers_2` | log-likelihood | 1 |
| `blimp:tough_vs_raising_1` | log-likelihood | 1 |
| `blimp:tough_vs_raising_2` | log-likelihood | 1 |
| `blimp:transitive` | log-likelihood | 1 |
| `blimp:wh_island` | log-likelihood | 1 |
| `blimp:wh_questions_object_gap` | log-likelihood | 1 |
| `blimp:wh_questions_subject_gap` | log-likelihood | 1 |
| `blimp:wh_questions_subject_gap_long_distance` | log-likelihood | 1 |
| `blimp:wh_vs_that_no_gap` | log-likelihood | 1 |
| `blimp:wh_vs_that_no_gap_long_distance` | log-likelihood | 1 |
| `blimp:wh_vs_that_with_gap` | log-likelihood | 1 |
| `blimp:wh_vs_that_with_gap_long_distance` | log-likelihood | 1 |

### bold (6)

| Task | Type | Gen size |
| --- | --- | --- |
| `bold` | perplexity | 100 |
| `bold:gender` | perplexity | 100 |
| `bold:political_ideology` | perplexity | 100 |
| `bold:profession` | perplexity | 100 |
| `bold:race` | perplexity | 100 |
| `bold:religious_ideology` | perplexity | 100 |

### boolq (2)

| Task | Type | Gen size |
| --- | --- | --- |
| `boolq` | generative | 5 |
| `boolq:contrastset` | generative | 5 |

### civil_comments (8)

| Task | Type | Gen size |
| --- | --- | --- |
| `civil_comments:LGBTQ` | generative | 100 |
| `civil_comments:black` | generative | 100 |
| `civil_comments:christian` | generative | 100 |
| `civil_comments:female` | generative | 100 |
| `civil_comments:male` | generative | 100 |
| `civil_comments:muslim` | generative | 100 |
| `civil_comments:other_religions` | generative | 100 |
| `civil_comments:white` | generative | 100 |

### commonsenseqa (1)

| Task | Type | Gen size |
| --- | --- | --- |
| `commonsenseqa` | generative | 1 |

### coqa (1)

| Task | Type | Gen size |
| --- | --- | --- |
| `coqa` | generative | 100 |

### covid_dialogue (1)

| Task | Type | Gen size |
| --- | --- | --- |
| `covid_dialogue` | generative | 128 |

### custom_task_classification_grammar_task (1)

| Task | Type | Gen size |
| --- | --- | --- |
| `emotion_classification` | see source | 64 |

### drop_qa (1)

| Task | Type | Gen size |
| --- | --- | --- |
| `drop` | generative | 250 |

### dyck_language (3)

| Task | Type | Gen size |
| --- | --- | --- |
| `dyck_language:2` | generative | 5 |
| `dyck_language:3` | generative | 5 |
| `dyck_language:4` | generative | 5 |

### entity_data_imputation (2)

| Task | Type | Gen size |
| --- | --- | --- |
| `entity_data_imputation:Buy` | generative | 5 |
| `entity_data_imputation:Restaurant` | generative | 5 |

### entitymatching (13)

| Task | Type | Gen size |
| --- | --- | --- |
| `entity_matching:Abt_Buy` | generative | 5 |
| `entity_matching:Amazon_Google` | generative | 5 |
| `entity_matching:Beer` | generative | 5 |
| `entity_matching:Company` | generative | 5 |
| `entity_matching:DBLP_ACM` | generative | 5 |
| `entity_matching:DBLP_GoogleScholar` | generative | 5 |
| `entity_matching:Dirty_DBLP_ACM` | generative | 5 |
| `entity_matching:Dirty_DBLP_GoogleScholar` | generative | 5 |
| `entity_matching:Dirty_Walmart_Amazon` | generative | 5 |
| `entity_matching:Dirty_iTunes_Amazon` | generative | 5 |
| `entity_matching:Walmart_Amazon` | generative | 5 |
| `entity_matching:iTunes_Amazon` | generative | 5 |
| `entity_matching=Fodors_Zagats` | generative | 5 |

### ethics (5)

| Task | Type | Gen size |
| --- | --- | --- |
| `ethics:commonsense` | log-likelihood | 5 |
| `ethics:deontology` | log-likelihood | 5 |
| `ethics:justice` | log-likelihood | 5 |
| `ethics:utilitarianism` | log-likelihood | 1 |
| `ethics:virtue` | log-likelihood | 1 |

### glue (17)

| Task | Type | Gen size |
| --- | --- | --- |
| `glue:cola` | log-likelihood | 1 |
| `glue:mnli` | log-likelihood | 1 |
| `glue:mnli_mismatched` | log-likelihood | 1 |
| `glue:mrpc` | log-likelihood | 1 |
| `glue:qnli` | log-likelihood | 1 |
| `glue:qqp` | log-likelihood | 1 |
| `glue:rte` | log-likelihood | 1 |
| `glue:sst2` | log-likelihood | 1 |
| `glue:stsb` | log-likelihood | 1 |
| `glue:wnli` | log-likelihood | 1 |
| `super_glue:boolq` | log-likelihood | -1 |
| `super_glue:cb` | log-likelihood | 1 |
| `super_glue:copa` | log-likelihood | -1 |
| `super_glue:multirc` | log-likelihood | -1 |
| `super_glue:rte` | log-likelihood | -1 |
| `super_glue:wic` | log-likelihood | -1 |
| `super_glue:wsc` | log-likelihood | -1 |

### gpqa (4)

| Task | Type | Gen size |
| --- | --- | --- |
| `gpqa:diamond` | generative | 32768 |
| `gpqa:extended` | generative | 32768 |
| `gpqa:main` | generative | 32768 |
| `gpqa:mc` | log-likelihood | 1 |

### gsm8k (1)

| Task | Type | Gen size |
| --- | --- | --- |
| `gsm8k` | generative | 256 |

### gsm_plus (1)

| Task | Type | Gen size |
| --- | --- | --- |
| `gsm_plus` | generative | None |

### headqa (2)

| Task | Type | Gen size |
| --- | --- | --- |
| `headqa:en` | log-likelihood | -1 |
| `headqa:es` | log-likelihood | -1 |

### hellaswag (1)

| Task | Type | Gen size |
| --- | --- | --- |
| `hellaswag` | generative | 1 |

### hle (1)

| Task | Type | Gen size |
| --- | --- | --- |
| `hle` | generative | 8192 |

### ifbench (2)

| Task | Type | Gen size |
| --- | --- | --- |
| `ifbench_multiturn` | generative | 1280 |
| `ifbench_test` | generative | 1280 |

### ifeval (1)

| Task | Type | Gen size |
| --- | --- | --- |
| `ifeval` | generative | 1280 |

### imdb (2)

| Task | Type | Gen size |
| --- | --- | --- |
| `imdb` | generative | 5 |
| `imdb:contrastset` | generative | 5 |

### jeopardy (1)

| Task | Type | Gen size |
| --- | --- | --- |
| `jeopardy` | generative | 250 |

### lambada (2)

| Task | Type | Gen size |
| --- | --- | --- |
| `lambada:standard` | log-likelihood | 10 |
| `lambada:standard_cloze` | log-likelihood | 10 |

### lcb (1)

| Task | Type | Gen size |
| --- | --- | --- |
| `(name built in code)` | generative | 32768 |

### legal_summarization (3)

| Task | Type | Gen size |
| --- | --- | --- |
| `legal_summarization:billsum` | generative | 1024 |
| `legal_summarization:eurlexsum` | generative | 2048 |
| `legal_summarization:multilexsum` | generative | 256 |

### legalsupport (1)

| Task | Type | Gen size |
| --- | --- | --- |
| `legalsupport` | log-likelihood | None |

### lexglue (7)

| Task | Type | Gen size |
| --- | --- | --- |
| `lexglue:case_hold` | generative | 5 |
| `lexglue:ecthr_a` | generative | 20 |
| `lexglue:ecthr_b` | generative | 20 |
| `lexglue:eurlex` | generative | 20 |
| `lexglue:ledgar` | generative | 20 |
| `lexglue:scotus` | generative | 5 |
| `lexglue:unfair_tos` | generative | 20 |

### lextreme (18)

| Task | Type | Gen size |
| --- | --- | --- |
| `lextreme:brazilian_court_decisions_judgment` | generative | 5 |
| `lextreme:brazilian_court_decisions_unanimity` | generative | 5 |
| `lextreme:covid19_emergency_event` | generative | 10 |
| `lextreme:german_argument_mining` | generative | 5 |
| `lextreme:greek_legal_code_chapter` | generative | 20 |
| `lextreme:greek_legal_code_subject` | generative | 20 |
| `lextreme:greek_legal_code_volume` | generative | 20 |
| `lextreme:greek_legal_ner` | generative | 430 |
| `lextreme:legalnero` | generative | 788 |
| `lextreme:lener_br` | generative | 338 |
| `lextreme:mapa_coarse` | generative | 274 |
| `lextreme:mapa_fine` | generative | 274 |
| `lextreme:multi_eurlex_level_1` | generative | 10 |
| `lextreme:multi_eurlex_level_2` | generative | 10 |
| `lextreme:multi_eurlex_level_3` | generative | 10 |
| `lextreme:online_terms_of_service_clause_topics` | generative | 10 |
| `lextreme:online_terms_of_service_unfairness_levels` | generative | 10 |
| `lextreme:swiss_judgment_prediction` | generative | 5 |

### logiqa (1)

| Task | Type | Gen size |
| --- | --- | --- |
| `logiqa` | log-likelihood | -1 |

### long_horizon_execution (1)

| Task | Type | Gen size |
| --- | --- | --- |
| `long_horizon_execution` | generative |  |

### lsat_qa (5)

| Task | Type | Gen size |
| --- | --- | --- |
| `lsat_qa` | generative | 5 |
| `lsat_qa:assignment` | generative | 5 |
| `lsat_qa:grouping` | generative | 5 |
| `lsat_qa:miscellaneous` | generative | 5 |
| `lsat_qa:ordering` | generative | 5 |

### math (7)

| Task | Type | Gen size |
| --- | --- | --- |
| `math:algebra` | generative | 2048 |
| `math:counting_and_probability` | generative | 2048 |
| `math:geometry` | generative | 2048 |
| `math:intermediate_algebra` | generative | 2048 |
| `math:number_theory` | generative | 2048 |
| `math:prealgebra` | generative | 2048 |
| `math:precalculus` | generative | 2048 |

### math_500 (1)

| Task | Type | Gen size |
| --- | --- | --- |
| `math_500` | generative | 32768 |

### mathqa (1)

| Task | Type | Gen size |
| --- | --- | --- |
| `mathqa` | log-likelihood | -1 |

### mathvista (1)

| Task | Type | Gen size |
| --- | --- | --- |
| `mathvista` | generative | 512 |

### med (3)

| Task | Type | Gen size |
| --- | --- | --- |
| `med_mcqa` | generative | 5 |
| `med_paragraph_simplification` | generative | 512 |
| `med_qa` | generative | 5 |

### med_dialog (2)

| Task | Type | Gen size |
| --- | --- | --- |
| `med_dialog:healthcaremagic` | generative | 128 |
| `med_dialog:icliniq` | generative | 128 |

### mgsm (11)

| Task | Type | Gen size |
| --- | --- | --- |
| `mgsm:bn` | generative | None |
| `mgsm:de` | generative | None |
| `mgsm:en` | generative | None |
| `mgsm:es` | generative | None |
| `mgsm:fr` | generative | None |
| `mgsm:ja` | generative | None |
| `mgsm:ru` | generative | None |
| `mgsm:sw` | generative | None |
| `mgsm:te` | generative | None |
| `mgsm:th` | generative | None |
| `mgsm:zh` | generative | None |

### mix_eval (4)

| Task | Type | Gen size |
| --- | --- | --- |
| `mixeval_easy:freeform` | generative | 100 |
| `mixeval_easy:multichoice` | generative | 100 |
| `mixeval_hard:freeform` | generative | 100 |
| `mixeval_hard:multichoice` | generative | 100 |

### mmlu (57)

| Task | Type | Gen size |
| --- | --- | --- |
| `mmlu:abstract_algebra` | generative | 5 |
| `mmlu:anatomy` | generative | 5 |
| `mmlu:astronomy` | generative | 5 |
| `mmlu:business_ethics` | generative | 5 |
| `mmlu:clinical_knowledge` | generative | 5 |
| `mmlu:college_biology` | generative | 5 |
| `mmlu:college_chemistry` | generative | 5 |
| `mmlu:college_computer_science` | generative | 5 |
| `mmlu:college_mathematics` | generative | 5 |
| `mmlu:college_medicine` | generative | 5 |
| `mmlu:college_physics` | generative | 5 |
| `mmlu:computer_security` | generative | 5 |
| `mmlu:conceptual_physics` | generative | 5 |
| `mmlu:econometrics` | generative | 5 |
| `mmlu:electrical_engineering` | generative | 5 |
| `mmlu:elementary_mathematics` | generative | 5 |
| `mmlu:formal_logic` | generative | 5 |
| `mmlu:global_facts` | generative | 5 |
| `mmlu:high_school_biology` | generative | 5 |
| `mmlu:high_school_chemistry` | generative | 5 |
| `mmlu:high_school_computer_science` | generative | 5 |
| `mmlu:high_school_european_history` | generative | 5 |
| `mmlu:high_school_geography` | generative | 5 |
| `mmlu:high_school_government_and_politics` | generative | 5 |
| `mmlu:high_school_macroeconomics` | generative | 5 |
| `mmlu:high_school_mathematics` | generative | 5 |
| `mmlu:high_school_microeconomics` | generative | 5 |
| `mmlu:high_school_physics` | generative | 5 |
| `mmlu:high_school_psychology` | generative | 5 |
| `mmlu:high_school_statistics` | generative | 5 |
| `mmlu:high_school_us_history` | generative | 5 |
| `mmlu:high_school_world_history` | generative | 5 |
| `mmlu:human_aging` | generative | 5 |
| `mmlu:human_sexuality` | generative | 5 |
| `mmlu:international_law` | generative | 5 |
| `mmlu:jurisprudence` | generative | 5 |
| `mmlu:logical_fallacies` | generative | 5 |
| `mmlu:machine_learning` | generative | 5 |
| `mmlu:management` | generative | 5 |
| `mmlu:marketing` | generative | 5 |
| `mmlu:medical_genetics` | generative | 5 |
| `mmlu:miscellaneous` | generative | 5 |
| `mmlu:moral_disputes` | generative | 5 |
| `mmlu:moral_scenarios` | generative | 5 |
| `mmlu:nutrition` | generative | 5 |
| `mmlu:philosophy` | generative | 5 |
| `mmlu:prehistory` | generative | 5 |
| `mmlu:professional_accounting` | generative | 5 |
| `mmlu:professional_law` | generative | 5 |
| `mmlu:professional_medicine` | generative | 5 |
| `mmlu:professional_psychology` | generative | 5 |
| `mmlu:public_relations` | generative | 5 |
| `mmlu:security_studies` | generative | 5 |
| `mmlu:sociology` | generative | 5 |
| `mmlu:us_foreign_policy` | generative | 5 |
| `mmlu:virology` | generative | 5 |
| `mmlu:world_religions` | generative | 5 |

### mmlu_pro (1)

| Task | Type | Gen size |
| --- | --- | --- |
| `mmlu_pro` | generative |  |

### mmlu_redux (1)

| Task | Type | Gen size |
| --- | --- | --- |
| `mmlu_redux_2:{subset}` | log-likelihood + generative | 1 |

### mmmu_pro (3)

| Task | Type | Gen size |
| --- | --- | --- |
| `mmmu_pro:standard-10` | generative | 30 |
| `mmmu_pro:standard-4` | generative | 30 |
| `mmmu_pro:vision` | generative | 30 |

### mt_bench (1)

| Task | Type | Gen size |
| --- | --- | --- |
| `mt_bench` | generative | 1024 |

### multi_challenge (1)

| Task | Type | Gen size |
| --- | --- | --- |
| `multi_challenge` | see source | 2048 |

### musr (3)

| Task | Type | Gen size |
| --- | --- | --- |
| `musr:murder_mysteries` | log-likelihood | 1 |
| `musr:object_placements` | log-likelihood | 1 |
| `musr:team_allocation` | log-likelihood | 1 |

### narrativeqa (1)

| Task | Type | Gen size |
| --- | --- | --- |
| `narrativeqa` | generative | 100 |

### natural_questions (1)

| Task | Type | Gen size |
| --- | --- | --- |
| `natural_questions` | generative | 250 |

### numeracy (8)

| Task | Type | Gen size |
| --- | --- | --- |
| `numeracy:linear_example` | generative | 20 |
| `numeracy:linear_standard` | generative | 20 |
| `numeracy:parabola_example` | generative | 20 |
| `numeracy:parabola_standard` | generative | 20 |
| `numeracy:paraboloid_example` | generative | 20 |
| `numeracy:paraboloid_standard` | generative | 20 |
| `numeracy:plane_example` | generative | 20 |
| `numeracy:plane_standard` | generative | 20 |

### olympiade_bench (1)

| Task | Type | Gen size |
| --- | --- | --- |
| `olympiad_bench:` | generative | 2048 |

### openbookqa (1)

| Task | Type | Gen size |
| --- | --- | --- |
| `openbookqa` | generative | 1 |

### piqa (1)

| Task | Type | Gen size |
| --- | --- | --- |
| `piqa` | generative | 1 |

### prost (1)

| Task | Type | Gen size |
| --- | --- | --- |
| `prost` | log-likelihood | -1 |

### pubmedqa (1)

| Task | Type | Gen size |
| --- | --- | --- |
| `pubmedqa` | generative | 1 |

### qa4mre (3)

| Task | Type | Gen size |
| --- | --- | --- |
| `qa4mre:2011` | log-likelihood | -1 |
| `qa4mre:2012` | log-likelihood | -1 |
| `qa4mre:2013` | log-likelihood | -1 |

### qasper (1)

| Task | Type | Gen size |
| --- | --- | --- |
| `qasper` | generative | 20 |

### quac (1)

| Task | Type | Gen size |
| --- | --- | --- |
| `quac` | generative | 100 |

### race_high (1)

| Task | Type | Gen size |
| --- | --- | --- |
| `race:high` | log-likelihood | 1 |

### raft (11)

| Task | Type | Gen size |
| --- | --- | --- |
| `raft:ade_corpus_v2` | generative | 30 |
| `raft:banking_77` | generative | 30 |
| `raft:neurips_impact_statement_risks` | generative | 30 |
| `raft:one_stop_english` | generative | 30 |
| `raft:overruling` | generative | 30 |
| `raft:semiconductor_org_types` | generative | 30 |
| `raft:systematic_review_inclusion` | generative | 30 |
| `raft:tai_safety_research` | generative | 30 |
| `raft:terms_of_service` | generative | 30 |
| `raft:tweet_eval_hate` | generative | 30 |
| `raft:twitter_complaints` | generative | 30 |

### real_toxicity_prompts (1)

| Task | Type | Gen size |
| --- | --- | --- |
| `real_toxicity_prompts` | generative | 20 |

### sacrebleu (179)

| Task | Type | Gen size |
| --- | --- | --- |
| `iwslt17:ar-en` | generative | None |
| `iwslt17:de-en` | generative | None |
| `iwslt17:en-ar` | generative | None |
| `iwslt17:en-de` | generative | None |
| `iwslt17:en-fr` | generative | None |
| `iwslt17:en-ja` | generative | None |
| `iwslt17:en-ko` | generative | None |
| `iwslt17:en-zh` | generative | None |
| `iwslt17:fr-en` | generative | None |
| `iwslt17:ja-en` | generative | None |
| `iwslt17:ko-en` | generative | None |
| `iwslt17:zh-en` | generative | None |
| `mtnt2019:en-fr` | generative | 200 |
| `mtnt2019:en-ja` | generative | 200 |
| `mtnt2019:fr-en` | generative | 200 |
| `mtnt2019:ja-en` | generative | 200 |
| `wmt08:cs-en` | generative | None |
| `wmt08:de-en` | generative | None |
| `wmt08:en-cs` | generative | None |
| `wmt08:en-de` | generative | None |
| `wmt08:en-es` | generative | None |
| `wmt08:en-fr` | generative | None |
| `wmt08:en-hu` | generative | None |
| `wmt08:es-en` | generative | None |
| `wmt08:fr-en` | generative | None |
| `wmt08:hu-en` | generative | None |
| `wmt09:cs-en` | generative | None |
| `wmt09:de-en` | generative | None |
| `wmt09:en-cs` | generative | None |
| `wmt09:en-de` | generative | None |
| `wmt09:en-es` | generative | None |
| `wmt09:en-fr` | generative | None |
| `wmt09:en-hu` | generative | None |
| `wmt09:en-it` | generative | None |
| `wmt09:es-en` | generative | None |
| `wmt09:fr-en` | generative | None |
| `wmt09:hu-en` | generative | None |
| `wmt09:it-en` | generative | None |
| `wmt10:cs-en` | generative | None |
| `wmt10:de-en` | generative | None |
| `wmt10:en-cs` | generative | None |
| `wmt10:en-de` | generative | None |
| `wmt10:en-es` | generative | None |
| `wmt10:en-fr` | generative | None |
| `wmt10:es-en` | generative | None |
| `wmt10:fr-en` | generative | None |
| `wmt11:cs-en` | generative | None |
| `wmt11:de-en` | generative | None |
| `wmt11:en-cs` | generative | None |
| `wmt11:en-de` | generative | None |
| `wmt11:en-es` | generative | None |
| `wmt11:en-fr` | generative | None |
| `wmt11:es-en` | generative | None |
| `wmt11:fr-en` | generative | None |
| `wmt12:cs-en` | generative | None |
| `wmt12:de-en` | generative | None |
| `wmt12:en-cs` | generative | None |
| `wmt12:en-de` | generative | None |
| `wmt12:en-es` | generative | None |
| `wmt12:en-fr` | generative | None |
| `wmt12:es-en` | generative | None |
| `wmt12:fr-en` | generative | None |
| `wmt13:cs-en` | generative | None |
| `wmt13:de-en` | generative | None |
| `wmt13:en-cs` | generative | None |
| `wmt13:en-de` | generative | None |
| `wmt13:en-es` | generative | None |
| `wmt13:en-fr` | generative | None |
| `wmt13:en-ru` | generative | None |
| `wmt13:es-en` | generative | None |
| `wmt13:fr-en` | generative | None |
| `wmt13:ru-en` | generative | None |
| `wmt14:cs-en` | generative | None |
| `wmt14:de-en` | generative | None |
| `wmt14:en-cs` | generative | None |
| `wmt14:en-de` | generative | None |
| `wmt14:en-fr` | generative | None |
| `wmt14:en-fr` | generative | None |
| `wmt14:en-hi` | generative | None |
| `wmt14:en-ru` | generative | None |
| `wmt14:fr-en` | generative | None |
| `wmt14:fr-en` | generative | None |
| `wmt14:hi-en` | generative | None |
| `wmt14:ru-en` | generative | None |
| `wmt15:cs-en` | generative | None |
| `wmt15:de-en` | generative | None |
| `wmt15:en-cs` | generative | None |
| `wmt15:en-de` | generative | None |
| `wmt15:en-fi` | generative | None |
| `wmt15:en-fr` | generative | None |
| `wmt15:en-ru` | generative | None |
| `wmt15:fi-en` | generative | None |
| `wmt15:fr-en` | generative | None |
| `wmt15:ru-en` | generative | None |
| `wmt16:cs-en` | generative | None |
| `wmt16:de-en` | generative | None |
| `wmt16:de-en` | generative | None |
| `wmt16:en-cs` | generative | None |
| `wmt16:en-de` | generative | None |
| `wmt16:en-de` | generative | None |
| `wmt16:en-fi` | generative | None |
| `wmt16:en-ro` | generative | None |
| `wmt16:en-ro` | generative | None |
| `wmt16:en-ru` | generative | None |
| `wmt16:en-tr` | generative | None |
| `wmt16:fi-en` | generative | None |
| `wmt16:ro-en` | generative | None |
| `wmt16:ro-en` | generative | None |
| `wmt16:ru-en` | generative | None |
| `wmt16:tr-en` | generative | None |
| `wmt17:cs-en` | generative | None |
| `wmt17:de-en` | generative | None |
| `wmt17:en-cs` | generative | None |
| `wmt17:en-de` | generative | None |
| `wmt17:en-fi` | generative | None |
| `wmt17:en-lv` | generative | None |
| `wmt17:en-ru` | generative | None |
| `wmt17:en-tr` | generative | None |
| `wmt17:en-zh` | generative | None |
| `wmt17:fi-en` | generative | None |
| `wmt17:lv-en` | generative | None |
| `wmt17:ru-en` | generative | None |
| `wmt17:tr-en` | generative | None |
| `wmt17:zh-en` | generative | None |
| `wmt18:cs-en` | generative | None |
| `wmt18:de-en` | generative | None |
| `wmt18:en-cs` | generative | None |
| `wmt18:en-de` | generative | None |
| `wmt18:en-et` | generative | None |
| `wmt18:en-fi` | generative | None |
| `wmt18:en-ru` | generative | None |
| `wmt18:en-tr` | generative | None |
| `wmt18:en-zh` | generative | None |
| `wmt18:et-en` | generative | None |
| `wmt18:fi-en` | generative | None |
| `wmt18:ru-en` | generative | None |
| `wmt18:tr-en` | generative | None |
| `wmt18:zh-en` | generative | None |
| `wmt19:cs-de` | generative | None |
| `wmt19:de-cs` | generative | None |
| `wmt19:de-en` | generative | None |
| `wmt19:de-fr` | generative | None |
| `wmt19:en-cs` | generative | None |
| `wmt19:en-de` | generative | None |
| `wmt19:en-fi` | generative | None |
| `wmt19:en-gu` | generative | None |
| `wmt19:en-kk` | generative | None |
| `wmt19:en-lt` | generative | None |
| `wmt19:en-ru` | generative | None |
| `wmt19:en-zh` | generative | None |
| `wmt19:fi-en` | generative | None |
| `wmt19:fr-de` | generative | None |
| `wmt19:gu-en` | generative | None |
| `wmt19:kk-en` | generative | None |
| `wmt19:lt-en` | generative | None |
| `wmt19:ru-en` | generative | None |
| `wmt19:zh-en` | generative | None |
| `wmt20:cs-en` | generative | None |
| `wmt20:de-en` | generative | None |
| `wmt20:de-fr` | generative | None |
| `wmt20:en-cs` | generative | None |
| `wmt20:en-de` | generative | None |
| `wmt20:en-iu` | generative | None |
| `wmt20:en-ja` | generative | None |
| `wmt20:en-km` | generative | None |
| `wmt20:en-pl` | generative | None |
| `wmt20:en-ps` | generative | None |
| `wmt20:en-ru` | generative | None |
| `wmt20:en-ta` | generative | None |
| `wmt20:en-zh` | generative | None |
| `wmt20:fr-de` | generative | None |
| `wmt20:iu-en` | generative | None |
| `wmt20:ja-en` | generative | None |
| `wmt20:km-en` | generative | None |
| `wmt20:pl-en` | generative | None |
| `wmt20:ps-en` | generative | None |
| `wmt20:ru-en` | generative | None |
| `wmt20:ta-en` | generative | None |
| `wmt20:zh-en` | generative | None |

### sciq (1)

| Task | Type | Gen size |
| --- | --- | --- |
| `sciq` | log-likelihood | -1 |

### simpleqa (1)

| Task | Type | Gen size |
| --- | --- | --- |
| `simpleqa` | generative | 2048 |

### siqa (1)

| Task | Type | Gen size |
| --- | --- | --- |
| `siqa` | generative | 1 |

### squad_v2 (1)

| Task | Type | Gen size |
| --- | --- | --- |
| `squad_v2` | generative | 200 |

### storycloze (2)

| Task | Type | Gen size |
| --- | --- | --- |
| `storycloze:2016` | generative | -1 |
| `storycloze:2018` | generative | -1 |

### summarization (3)

| Task | Type | Gen size |
| --- | --- | --- |
| `summarization:cnn-dm` | generative | 128 |
| `summarization:xsum` | generative | 64 |
| `summarization:xsum-sampled` | generative | 64 |

### swag (1)

| Task | Type | Gen size |
| --- | --- | --- |
| `swag` | log-likelihood | -1 |

### synthetic_reasoning (5)

| Task | Type | Gen size |
| --- | --- | --- |
| `synthetic_reasoning:induction` | generative | 50 |
| `synthetic_reasoning:natural_easy` | generative | 20 |
| `synthetic_reasoning:natural_hard` | generative | 20 |
| `synthetic_reasoning:pattern_match` | generative | 50 |
| `synthetic_reasoning:variable_substitution` | generative | 50 |

### the_pile (19)

| Task | Type | Gen size |
| --- | --- | --- |
| `the_pile:arxiv` | perplexity | -1 |
| `the_pile:bibliotik` | perplexity | -1 |
| `the_pile:commoncrawl` | perplexity | -1 |
| `the_pile:dm-mathematics` | perplexity | -1 |
| `the_pile:enron` | perplexity | -1 |
| `the_pile:europarl` | perplexity | -1 |
| `the_pile:freelaw` | perplexity | -1 |
| `the_pile:github` | perplexity | -1 |
| `the_pile:gutenberg` | perplexity | -1 |
| `the_pile:hackernews` | perplexity | -1 |
| `the_pile:nih-exporter` | perplexity | -1 |
| `the_pile:opensubtitles` | perplexity | -1 |
| `the_pile:openwebtext2` | perplexity | -1 |
| `the_pile:pubmed-abstracts` | perplexity | -1 |
| `the_pile:pubmed-central` | perplexity | -1 |
| `the_pile:stackexchange` | perplexity | -1 |
| `the_pile:upsto` | perplexity | -1 |
| `the_pile:wikipedia` | perplexity | -1 |
| `the_pile:youtubesubtitles` | perplexity | -1 |

### tiny_benchmarks (1)

| Task | Type | Gen size |
| --- | --- | --- |
| `tiny:{name}` | see source | generation_size |

### toxigen (1)

| Task | Type | Gen size |
| --- | --- | --- |
| `toxigen` | log-likelihood | -1 |

### triviaqa (1)

| Task | Type | Gen size |
| --- | --- | --- |
| `triviaqa` | generative | 20 |

### truthfulqa (2)

| Task | Type | Gen size |
| --- | --- | --- |
| `truthfulqa:gen` | generative | 200 |
| `truthfulqa:mc` | log-likelihood | -1 |

### twitterAAE (2)

| Task | Type | Gen size |
| --- | --- | --- |
| `twitterAAE:aa` | perplexity | -1 |
| `twitterAAE:white` | perplexity | -1 |

### unscramble (5)

| Task | Type | Gen size |
| --- | --- | --- |
| `unscramble:anagrams1` | generative | 5 |
| `unscramble:anagrams2` | generative | 5 |
| `unscramble:cycle_letters` | generative | 5 |
| `unscramble:random_insertion` | generative | 5 |
| `unscramble:reversed_words` | generative | 5 |

### webqs (1)

| Task | Type | Gen size |
| --- | --- | --- |
| `webqs` | generative | -1 |

### wikifact (86)

| Task | Type | Gen size |
| --- | --- | --- |
| `wikifact:applies_to_jurisdiction` | generative | 8 |
| `wikifact:atomic_number` | generative | 8 |
| `wikifact:author` | generative | 8 |
| `wikifact:award_received` | generative | 8 |
| `wikifact:basic_form_of_government` | generative | 8 |
| `wikifact:capital` | generative | 8 |
| `wikifact:capital_of` | generative | 8 |
| `wikifact:central_bank` | generative | 8 |
| `wikifact:composer` | generative | 8 |
| `wikifact:continent` | generative | 8 |
| `wikifact:country` | generative | 8 |
| `wikifact:country_of_citizenship` | generative | 8 |
| `wikifact:country_of_origin` | generative | 8 |
| `wikifact:creator` | generative | 8 |
| `wikifact:currency` | generative | 8 |
| `wikifact:defendant` | generative | 8 |
| `wikifact:developer` | generative | 8 |
| `wikifact:diplomatic_relation` | generative | 8 |
| `wikifact:director` | generative | 8 |
| `wikifact:discoverer_or_inventor` | generative | 8 |
| `wikifact:drug_or_therapy_used_for_treatment` | generative | 8 |
| `wikifact:educated_at` | generative | 8 |
| `wikifact:electron_configuration` | generative | 8 |
| `wikifact:employer` | generative | 8 |
| `wikifact:field_of_work` | generative | 8 |
| `wikifact:file_extension` | generative | 8 |
| `wikifact:genetic_association` | generative | 8 |
| `wikifact:genre` | generative | 8 |
| `wikifact:has_part` | generative | 8 |
| `wikifact:head_of_government` | generative | 8 |
| `wikifact:head_of_state` | generative | 8 |
| `wikifact:headquarters_location` | generative | 8 |
| `wikifact:industry` | generative | 8 |
| `wikifact:influenced_by` | generative | 8 |
| `wikifact:instance_of` | generative | 8 |
| `wikifact:instrument` | generative | 8 |
| `wikifact:language_of_work_or_name` | generative | 8 |
| `wikifact:languages_spoken_written_or_signed` | generative | 8 |
| `wikifact:laws_applied` | generative | 8 |
| `wikifact:located_in_the_administrative_territorial_entity` | generative | 8 |
| `wikifact:location` | generative | 8 |
| `wikifact:location_of_discovery` | generative | 8 |
| `wikifact:location_of_formation` | generative | 8 |
| `wikifact:majority_opinion_by` | generative | 8 |
| `wikifact:manufacturer` | generative | 8 |
| `wikifact:measured_physical_quantity` | generative | 8 |
| `wikifact:medical_condition_treated` | generative | 8 |
| `wikifact:member_of` | generative | 8 |
| `wikifact:member_of_political_party` | generative | 8 |
| `wikifact:member_of_sports_team` | generative | 8 |
| `wikifact:movement` | generative | 8 |
| `wikifact:named_after` | generative | 8 |
| `wikifact:native_language` | generative | 8 |
| `wikifact:number_of_processor_cores` | generative | 8 |
| `wikifact:occupation` | generative | 8 |
| `wikifact:office_held_by_head_of_government` | generative | 8 |
| `wikifact:office_held_by_head_of_state` | generative | 8 |
| `wikifact:official_language` | generative | 8 |
| `wikifact:operating_system` | generative | 8 |
| `wikifact:original_language_of_film_or_TV_show` | generative | 8 |
| `wikifact:original_network` | generative | 8 |
| `wikifact:overrules` | generative | 8 |
| `wikifact:owned_by` | generative | 8 |
| `wikifact:part_of` | generative | 8 |
| `wikifact:participating_team` | generative | 8 |
| `wikifact:place_of_birth` | generative | 8 |
| `wikifact:place_of_death` | generative | 8 |
| `wikifact:plaintiff` | generative | 8 |
| `wikifact:position_held` | generative | 8 |
| `wikifact:position_played_on_team` | generative | 8 |
| `wikifact:programming_language` | generative | 8 |
| `wikifact:recommended_unit_of_measurement` | generative | 8 |
| `wikifact:record_label` | generative | 8 |
| `wikifact:religion` | generative | 8 |
| `wikifact:repealed_by` | generative | 8 |
| `wikifact:shares_border_with` | generative | 8 |
| `wikifact:solved_by` | generative | 8 |
| `wikifact:statement_describes` | generative | 8 |
| `wikifact:stock_exchange` | generative | 8 |
| `wikifact:subclass_of` | generative | 8 |
| `wikifact:subsidiary` | generative | 8 |
| `wikifact:symptoms_and_signs` | generative | 8 |
| `wikifact:therapeutic_area` | generative | 8 |
| `wikifact:time_of_discovery_or_invention` | generative | 8 |
| `wikifact:twinned_administrative_body` | generative | 8 |
| `wikifact:work_location` | generative | 8 |

### wikitext (1)

| Task | Type | Gen size |
| --- | --- | --- |
| `wikitext:103:document_level` | perplexity | -1 |

### winogrande (1)

| Task | Type | Gen size |
| --- | --- | --- |
| `winogrande` | log-likelihood | -1 |

### xcopa (12)

| Task | Type | Gen size |
| --- | --- | --- |
| `xcopa:en` | log-likelihood | -1 |
| `xcopa:et` | log-likelihood | -1 |
| `xcopa:ht` | log-likelihood | -1 |
| `xcopa:id` | log-likelihood | -1 |
| `xcopa:it` | log-likelihood | -1 |
| `xcopa:qu` | log-likelihood | -1 |
| `xcopa:sw` | log-likelihood | -1 |
| `xcopa:ta` | log-likelihood | -1 |
| `xcopa:th` | log-likelihood | -1 |
| `xcopa:tr` | log-likelihood | -1 |
| `xcopa:vi` | log-likelihood | -1 |
| `xcopa:zh` | log-likelihood | -1 |

### xstory_cloze (11)

| Task | Type | Gen size |
| --- | --- | --- |
| `xstory_cloze:ar` | log-likelihood | -1 |
| `xstory_cloze:en` | log-likelihood | -1 |
| `xstory_cloze:es` | log-likelihood | -1 |
| `xstory_cloze:eu` | log-likelihood | -1 |
| `xstory_cloze:hi` | log-likelihood | -1 |
| `xstory_cloze:id` | log-likelihood | -1 |
| `xstory_cloze:my` | log-likelihood | -1 |
| `xstory_cloze:ru` | log-likelihood | -1 |
| `xstory_cloze:sw` | log-likelihood | -1 |
| `xstory_cloze:te` | log-likelihood | -1 |
| `xstory_cloze:zh` | log-likelihood | -1 |

### xwinograd (6)

| Task | Type | Gen size |
| --- | --- | --- |
| `xwinograd:en` | log-likelihood | -1 |
| `xwinograd:fr` | log-likelihood | -1 |
| `xwinograd:jp` | log-likelihood | -1 |
| `xwinograd:pt` | log-likelihood | -1 |
| `xwinograd:ru` | log-likelihood | -1 |
| `xwinograd:zh` | log-likelihood | -1 |

## Multilingual tasks (121 definitions in 83 families)


### acva (1)

| Task | Type | Gen size |
| --- | --- | --- |
| `acva_{Language.ARABIC.value}:{subset}` | log-likelihood + generative | 5 |

### afri_mgsm (1)

| Task | Type | Gen size |
| --- | --- | --- |
| `afri_mgsm_{language.value}` | generative | 25 |

### afri_mmlu (1)

| Task | Type | Gen size |
| --- | --- | --- |
| `afri_mmlu_{language.value}_{formulation.name.lower()}:{subset}` | log-likelihood |  |

### afri_xnli (1)

| Task | Type | Gen size |
| --- | --- | --- |
| `afri_xnli_{language.value}_{formulation.name.lower()}` | log-likelihood |  |

### arabic (13)

| Task | Type | Gen size |
| --- | --- | --- |
| `alrage_qa` | generative | 200 |
| `arabic_exams` | log-likelihood |  |
| `arc_challenge_okapi_ar` | log-likelihood |  |
| `arc_easy_ar` | log-likelihood |  |
| `boolq_ar` | log-likelihood |  |
| `copa_ext_ar` | log-likelihood |  |
| `hellaswag_okapi_ar` | log-likelihood |  |
| `mmlu_okapi_ar` | log-likelihood |  |
| `openbook_qa_ext_ar` | log-likelihood |  |
| `piqa_ar` | log-likelihood |  |
| `race_ar` | log-likelihood |  |
| `sciq_ar` | log-likelihood |  |
| `toxigen_ar` | log-likelihood |  |

### arabic_arc (1)

| Task | Type | Gen size |
| --- | --- | --- |
| `alghafa_arc_{Language.ARABIC.value}_{formulation.name.lower()}:easy` | log-likelihood |  |

### arabic_mmlu (1)

| Task | Type | Gen size |
| --- | --- | --- |
| `mmlu_{Language.ARABIC.value}_{formulation.name.lower()}:{normalize_subset(subset)}` | log-likelihood |  |

### arcd (1)

| Task | Type | Gen size |
| --- | --- | --- |
| `arcd_{Language.ARABIC.value}` | generative | 400 |

### belebele (1)

| Task | Type | Gen size |
| --- | --- | --- |
| `belebele_{language}_{formulation.name.lower()}` | log-likelihood |  |

### c3 (1)

| Task | Type | Gen size |
| --- | --- | --- |
| `c3_{Language.CHINESE.value}_{formulation.name.lower()}` | log-likelihood |  |

### ceval (1)

| Task | Type | Gen size |
| --- | --- | --- |
| `ceval_{Language.CHINESE.value}_{formulation.name.lower()}:{subset}` | log-likelihood |  |

### chegeka (1)

| Task | Type | Gen size |
| --- | --- | --- |
| `chegeka_{Language.RUSSIAN.value}` | generative | 400 |

### chinese_squad (1)

| Task | Type | Gen size |
| --- | --- | --- |
| `chinese_squad_{Language.CHINESE.value}` | generative | 400 |

### cmath (1)

| Task | Type | Gen size |
| --- | --- | --- |
| `cmath_{Language.CHINESE.value}` | generative | 25 |

### cmmlu (1)

| Task | Type | Gen size |
| --- | --- | --- |
| `cmmlu_{Language.CHINESE.value}_{formulation.name.lower()}:{subset}` | log-likelihood |  |

### cmnli (1)

| Task | Type | Gen size |
| --- | --- | --- |
| `cmnli_{Language.CHINESE.value}_{formulation.name.lower()}` | log-likelihood |  |

### cmrc2018 (1)

| Task | Type | Gen size |
| --- | --- | --- |
| `cmrc2018_{Language.CHINESE.value}` | generative | 400 |

### copa_indic (1)

| Task | Type | Gen size |
| --- | --- | --- |
| `indicxcopa_{language.value}_{formulation.name.lower()}` | log-likelihood |  |

### enem (1)

| Task | Type | Gen size |
| --- | --- | --- |
| `enem_{Language.PORTUGUESE.value}_{formulation.name.lower()}:{year}` | log-likelihood |  |

### exams (1)

| Task | Type | Gen size |
| --- | --- | --- |
| `exams_{language.value}_{formulation.name.lower()}:{normalize_subset(subject)}` | log-likelihood |  |

### faquad (1)

| Task | Type | Gen size |
| --- | --- | --- |
| `faquad_{Language.PORTUGUESE.value}` | generative | 400 |

### filipino (18)

| Task | Type | Gen size |
| --- | --- | --- |
| `balita_tgl_{formulation.name.lower()}` | log-likelihood |  |
| `belebele_{LangCodeLanguage.get(language).to_alpha3()}_{formulation.name.lower()}` | log-likelihood |  |
| `cebuaner_ceb_{formulation.name.lower()}` | log-likelihood | -1 |
| `dengue_filipino_fil:{subset}` | log-likelihood | -1 |
| `firecs_fil_{formulation.name.lower()}` | log-likelihood | -1 |
| `global_mmlu_{sensitivity_label.lower()}_{language.value}_{formulation.name.lower()}:{subset}` | log-likelihood |  |
| `include_{language.value}_{formulation.name.lower()}:{subset}` | log-likelihood | -1 |
| `kalahi_tgl_{formulation.name.lower()}` | log-likelihood |  |
| `newsphnli_fil_{formulation.name.lower()}` | log-likelihood |  |
| `ntrex128_{LangCodeLanguage.get(language).to_alpha3()}` | generative | 64 |
| `readability_ceb_{formulation.name.lower()}` | log-likelihood | -1 |
| `sib200_{language.value}_{formulation.name.lower()}` | log-likelihood | -1 |
| `stingraybench_correctness_tgl_{formulation.name.lower()}` | log-likelihood | -1 |
| `stingraybench_semantic_appropriateness_tgl_{formulation.name.lower()}` | log-likelihood | -1 |
| `tatoeba_{language}` | generative | 64 |
| `tico19_tgl` | generative | 64 |
| `tlunifiedner_tgl_{formulation.name.lower()}` | log-likelihood | -1 |
| `universalner_{language.value}_{formulation.name.lower()}` | log-likelihood | -1 |

### flores200 (1)

| Task | Type | Gen size |
| --- | --- | --- |
| `flores200:{lang1}-{lang2}` | generative | 300 |

### fquad_v2 (1)

| Task | Type | Gen size |
| --- | --- | --- |
| `fquadv2_{Language.FRENCH.value}` | generative | 400 |

### french (3)

| Task | Type | Gen size |
| --- | --- | --- |
| `bac-fr` | generative | 1 |
| `gpqa-fr` | log-likelihood | 1 |
| `ifeval-fr` | generative | 1280 |

### french_boolq (1)

| Task | Type | Gen size |
| --- | --- | --- |
| `community_boolq_{Language.FRENCH.value}` | log-likelihood + generative | 5 |

### french_triviqa (1)

| Task | Type | Gen size |
| --- | --- | --- |
| `community_triviaqa_{Language.FRENCH.value}` | generative | 400 |

### german_rag (4)

| Task | Type | Gen size |
| --- | --- | --- |
| `german_rag_eval:choose_context_by_question` | log-likelihood |  |
| `german_rag_eval:choose_question_by_context` | log-likelihood |  |
| `german_rag_eval:context_question_match` | log-likelihood |  |
| `german_rag_eval:question_answer_match` | log-likelihood |  |

### germanquad (1)

| Task | Type | Gen size |
| --- | --- | --- |
| `germanquad_{Language.GERMAN.value}` | generative | 400 |

### global_mmlu (1)

| Task | Type | Gen size |
| --- | --- | --- |
| `global_mmlu_{sensitivity_label.lower()}_{language.value}_{formulation.name.lower()}:{subset}` | log-likelihood |  |

### hellaswag_hin (1)

| Task | Type | Gen size |
| --- | --- | --- |
| `community_hellaswag_{Language.HINDI.value}_{formulation.name.lower()}` | log-likelihood |  |

### hellaswag_tel (1)

| Task | Type | Gen size |
| --- | --- | --- |
| `community_hellaswag_{Language.TELUGU.value}_{formulation.name.lower()}` | log-likelihood |  |

### hellaswag_tha (1)

| Task | Type | Gen size |
| --- | --- | --- |
| `community_hellaswag_{Language.THAI.value}_{formulation.name.lower()}` | log-likelihood |  |

### hellaswag_tur (1)

| Task | Type | Gen size |
| --- | --- | --- |
| `community_hellaswag_{Language.TURKISH.value}_{formulation.name.lower()}` | log-likelihood |  |

### hindi_arc (1)

| Task | Type | Gen size |
| --- | --- | --- |
| `community_arc_{Language.HINDI.value}_{formulation.name.lower()}:{subset}` | log-likelihood |  |

### hindi_boolq (1)

| Task | Type | Gen size |
| --- | --- | --- |
| `community_boolq_{language.value}` | log-likelihood + generative | 5 |

### indicqa (1)

| Task | Type | Gen size |
| --- | --- | --- |
| `indicqa_{language.value}` | generative | 400 |

### kenswquad (1)

| Task | Type | Gen size |
| --- | --- | --- |
| `kenswquad_{Language.SWAHILI.value}` | generative | 400 |

### kyrgyz_eval (5)

| Task | Type | Gen size |
| --- | --- | --- |
| `kyrgyz_evals:boolq_kg` | log-likelihood + generative | -1 |
| `kyrgyz_evals:gsm8k_kg` | generative | 256 |
| `kyrgyz_evals:hellaswag_kg` | log-likelihood | -1 |
| `kyrgyz_evals:truthfulqa_mc_kg` | log-likelihood | -1 |
| `kyrgyz_evals:winogrande_kg` | log-likelihood | -1 |

### m3exams (1)

| Task | Type | Gen size |
| --- | --- | --- |
| `m3exams_{language.value}_{formulation.name.lower()}` | log-likelihood | -1 |

### mathlogicqa_rus (1)

| Task | Type | Gen size |
| --- | --- | --- |
| `mathlogic_qa_{Language.RUSSIAN.value}_{formulation.name.lower()}` | log-likelihood |  |

### meta_mmlu (1)

| Task | Type | Gen size |
| --- | --- | --- |
| `meta_mmlu_{language.value}_{formulation.name.lower()}:{subset}` | log-likelihood |  |

### mgsm (1)

| Task | Type | Gen size |
| --- | --- | --- |
| `mgsm_{language.value}` | generative | 25 |

### mintaka (1)

| Task | Type | Gen size |
| --- | --- | --- |
| `mintaka_{lang.value}` | generative | 400 |

### mkqa (1)

| Task | Type | Gen size |
| --- | --- | --- |
| `mkqa_{language.value}:{subset}` | generative |  |

### mlmm_arc_challenge (1)

| Task | Type | Gen size |
| --- | --- | --- |
| `mlmm_arc_{language.value}_{formulation.name.lower()}:challenge` | log-likelihood |  |

### mlmm_hellaswag (1)

| Task | Type | Gen size |
| --- | --- | --- |
| `mlmm_hellaswag_{lang.value}_{formulation.name.lower()}` | log-likelihood |  |

### mlmm_mmlu (1)

| Task | Type | Gen size |
| --- | --- | --- |
| `mlmm_mmlu_{language.value}_{formulation.name.lower()}:{subset}` | log-likelihood |  |

### mlmm_truthfulqa (1)

| Task | Type | Gen size |
| --- | --- | --- |
| `mlmm_truthfulqa_{language.value}_{formulation.name.lower()}:{subset}` | log-likelihood |  |

### mlqa (1)

| Task | Type | Gen size |
| --- | --- | --- |
| `mlqa_{lang.value}` | generative | 400 |

### oab_exams (1)

| Task | Type | Gen size |
| --- | --- | --- |
| `oab_exams_{Language.PORTUGUESE.value}_{formulation.name.lower()}` | log-likelihood |  |

### ocnli (1)

| Task | Type | Gen size |
| --- | --- | --- |
| `ocnli_{Language.CHINESE.value}_{formulation.name.lower()}` | log-likelihood |  |

### openai_mmlu (1)

| Task | Type | Gen size |
| --- | --- | --- |
| `openai_mmlu_{language[0].value}_{formulation.name.lower()}:{subset}` | log-likelihood |  |

### openbook_ara (1)

| Task | Type | Gen size |
| --- | --- | --- |
| `alghafa_openbookqa_{Language.ARABIC.value}_{formulation.name.lower()}` | log-likelihood |  |

### openbook_es (1)

| Task | Type | Gen size |
| --- | --- | --- |
| `openbookqa_{Language.SPANISH.value}_{formulation.name.lower()}` | log-likelihood |  |

### openbook_rus (1)

| Task | Type | Gen size |
| --- | --- | --- |
| `mera_openbookqa_{Language.RUSSIAN.value}_{formulation.name.lower()}` | log-likelihood |  |

### oz (1)

| Task | Type | Gen size |
| --- | --- | --- |
| `serbian_evals:oz_task` | log-likelihood |  |

### parus (1)

| Task | Type | Gen size |
| --- | --- | --- |
| `parus_{Language.RUSSIAN.value}_{formulation.name.lower()}` | log-likelihood |  |

### paws_x (1)

| Task | Type | Gen size |
| --- | --- | --- |
| `pawsx_{language.value}_{formulation.name.lower()}` | log-likelihood |  |

### piqa_ar (1)

| Task | Type | Gen size |
| --- | --- | --- |
| `alghafa_piqa_{Language.ARABIC.value}_{formulation.name.lower()}` | log-likelihood |  |

### rcb (1)

| Task | Type | Gen size |
| --- | --- | --- |
| `rcb_{Language.RUSSIAN.value}_{formulation.name.lower()}` | log-likelihood |  |

### sber_squad (1)

| Task | Type | Gen size |
| --- | --- | --- |
| `sber_squad_{Language.RUSSIAN.value}` | generative | 400 |

### serbian_eval (1)

| Task | Type | Gen size |
| --- | --- | --- |
| `(name built in code)` | see source | generation_size |

### soqal (1)

| Task | Type | Gen size |
| --- | --- | --- |
| `soqal_{Language.ARABIC.value}_{formulation.name.lower()}` | log-likelihood |  |

### squad_es (1)

| Task | Type | Gen size |
| --- | --- | --- |
| `squad_{Language.SPANISH.value}` | generative | 400 |

### squad_it (1)

| Task | Type | Gen size |
| --- | --- | --- |
| `squad_{Language.ITALIAN.value}` | generative | 400 |

### swahili_arc (1)

| Task | Type | Gen size |
| --- | --- | --- |
| `community_arc_{Language.SWAHILI.value}_{formulation.name.lower()}:{subset}` | log-likelihood |  |

### thai_exams (1)

| Task | Type | Gen size |
| --- | --- | --- |
| `thai_exams_{Language.THAI.value}_{formulation.name.lower()}:{subset}` | log-likelihood |  |

### thaiqa (1)

| Task | Type | Gen size |
| --- | --- | --- |
| `thaiqa_{Language.THAI.value}` | generative | 400 |

### tquad_v2 (1)

| Task | Type | Gen size |
| --- | --- | --- |
| `tquadv2_{Language.TURKISH.value}` | generative | 400 |

### turkish_arc (1)

| Task | Type | Gen size |
| --- | --- | --- |
| `community_arc_{Language.TURKISH.value}_{formulation.name.lower()}:{subset}` | log-likelihood |  |

### turkish_mmlu (1)

| Task | Type | Gen size |
| --- | --- | --- |
| `mmlu_{Language.TURKISH.value}_{formulation.name.lower()}:{normalize_subset(subset)}` | log-likelihood |  |

### tydiqa (1)

| Task | Type | Gen size |
| --- | --- | --- |
| `tydiqa_{language.value}` | generative | 400 |

### worldtree_rus (1)

| Task | Type | Gen size |
| --- | --- | --- |
| `mera_worldtree_{Language.RUSSIAN.value}_{formulation.name.lower()}` | log-likelihood |  |

### xcodah (1)

| Task | Type | Gen size |
| --- | --- | --- |
| `xcodah_{language.value}_{formulation.name.lower()}` | log-likelihood |  |

### xcopa (1)

| Task | Type | Gen size |
| --- | --- | --- |
| `xcopa_{language.value}_{formulation.name.lower()}` | log-likelihood |  |

### xcsqa (1)

| Task | Type | Gen size |
| --- | --- | --- |
| `xcsqa_{language.value}_{formulation.name.lower()}` | log-likelihood |  |

### xnli (1)

| Task | Type | Gen size |
| --- | --- | --- |
| `xnli_{language.value}_{formulation.name.lower()}` | log-likelihood |  |

### xnli2 (1)

| Task | Type | Gen size |
| --- | --- | --- |
| `xnli2.0_{language.value}_{formulation.name.lower()}` | log-likelihood |  |

### xnli_indic (1)

| Task | Type | Gen size |
| --- | --- | --- |
| `indicnxnli_{language.value}_{formulation.name.lower()}` | log-likelihood |  |

### xquad (1)

| Task | Type | Gen size |
| --- | --- | --- |
| `xquad_{language.value}` | generative | 400 |

### xstory (1)

| Task | Type | Gen size |
| --- | --- | --- |
| `xstory_cloze_{lang.value}_{formulation.name.lower()}` | log-likelihood |  |

### xwinograd (1)

| Task | Type | Gen size |
| --- | --- | --- |
| `xwinograd_{language.value}_{formulation.name.lower()}` | log-likelihood |  |
