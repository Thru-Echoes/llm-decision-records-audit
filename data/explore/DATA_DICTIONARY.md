# Data dictionary: chapter_papers_combined.csv

92 rows (one per chapter paper) and 211 columns. Built by `chapter1/explore/dataset.py`; inputs and their checksums are in provenance.json.

| Column | Meaning | Type | Missing | Values |
|---|---|---|---|---|
| paper_key | paper metadata (combined_usable_papers.csv) | text | 0 | 92 distinct |
| record_index | paper metadata (combined_usable_papers.csv) | text | 0 | 92 distinct |
| stratum | sampling stratum (field): BIO, CLM, NLP, RS, XD | category | 0 | CLM 23; NLP 20; BIO 17; RS 16; XD 16 |
| weights_changed | paper metadata (combined_usable_papers.csv) | category | 0 | no 71; yes 21 |
| model_trained_or_finetuned | paper metadata (combined_usable_papers.csv) | category | 75 | yes 17 |
| access_status | open access or paywalled | category | 0 | oa 61; paywalled 31 |
| year | paper metadata (combined_usable_papers.csv) | category | 0 | 2025 57; 2026 18; 2024 17 |
| journal | paper metadata (combined_usable_papers.csv) | text | 0 | 78 distinct |
| document_type | paper metadata (combined_usable_papers.csv) | category | 0 | Article 57; Conference paper 15; Proceedings Paper 14; Review 4; Article; Early Access 2 |
| title | paper metadata (combined_usable_papers.csv) | text | 0 | 92 distinct |
| doi | paper metadata (combined_usable_papers.csv) | text | 0 | 92 distinct |
| cohort | batch1 (first cohort), batch2 (second cohort) or both | category | 0 | batch1 43; batch2 42; both 7 |
| batch1_part | for first-cohort papers: frame or paywalled supplement | category | 0 |  42; frame 38; supplement 12 |
| paper_type | paper type as labeled by the human coders: APPLIED, MODEL, SYSTEM, APP | category | 0 | MODEL 27; APPLIED 24; SYSTEM 24; APP 17 |
| A1 | Rubric A1, Model named (0 absent, 1 partial, 2 full), lower bound | number | 0 | 0 to 2, median 1 |
| A2 | Rubric A2, Version or date (0 absent, 1 partial, 2 full), lower bound | number | 0 | 0 to 2, median 0 |
| A3 | Rubric A3, Access method (0 absent, 1 partial, 2 full), lower bound | number | 0 | 0 to 2, median 1 |
| B1 | Rubric B1, Tasks described (0 absent, 1 partial, 2 full), lower bound | number | 0 | 0 to 2, median 2 |
| B2 | Rubric B2, Human vs AI role delineation (0 absent, 1 partial, 2 full), lower bound | number | 0 | 0 to 2, median 1 |
| C1 | Rubric C1, Configuration rationale (0 absent, 1 partial, 2 full), lower bound | number | 0 | 0 to 2, median 1 |
| C2 | Rubric C2, Alternatives considered (0 absent, 1 partial, 2 full), lower bound | number | 0 | 0 to 2, median 1 |
| D1 | Rubric D1, Analytical decision visibility (0 absent, 1 partial, 2 full), lower bound | number | 0 | 0 to 2, median 1 |
| D2 | Rubric D2, Acceptance or rejection logging (0 absent, 1 partial, 2 full), lower bound | number | 0 | 0 to 2, median 0 |
| D3 | Rubric D3, Iteration and selection transparency (0 absent, 1 partial, 2 full), lower bound | number | 0 | 0 to 2, median 0 |
| E1 | Rubric E1, Verification method (0 absent, 1 partial, 2 full), lower bound | number | 0 | 0 to 2, median 2 |
| E2 | Rubric E2, Error characterization (0 absent, 1 partial, 2 full), lower bound | number | 0 | 0 to 2, median 1 |
| F1 | Rubric F1, Output-to-claims pathway (0 absent, 1 partial, 2 full), lower bound | number | 0 | 0 to 2, median 1 |
| F2 | Rubric F2, Uncertainty and limitations of the AI contribution (0 absent, 1 partial, 2 full), lower bound | number | 0 | 0 to 2, median 1 |
| G1 | Rubric G1, Prompt disclosure (0 absent, 1 partial, 2 full), lower bound | number | 0 | 0 to 2, median 1 |
| G2 | Rubric G2, Output verification artifacts (0 absent, 1 partial, 2 full), lower bound | number | 0 | 0 to 2, median 1 |
| G3 | Rubric G3, Code and workflow artifacts (0 absent, 1 partial, 2 full), lower bound | number | 0 | 0 to 2, median 0 |
| A1_upper | Rubric A1, Model named (0 absent, 1 partial, 2 full), upper bound where the cell is kept as a range | number | 0 | 0 to 2, median 1 |
| A2_upper | Rubric A2, Version or date (0 absent, 1 partial, 2 full), upper bound where the cell is kept as a range | number | 0 | 0 to 2, median 0 |
| A3_upper | Rubric A3, Access method (0 absent, 1 partial, 2 full), upper bound where the cell is kept as a range | number | 0 | 0 to 2, median 1 |
| B1_upper | Rubric B1, Tasks described (0 absent, 1 partial, 2 full), upper bound where the cell is kept as a range | number | 0 | 0 to 2, median 2 |
| B2_upper | Rubric B2, Human vs AI role delineation (0 absent, 1 partial, 2 full), upper bound where the cell is kept as a range | number | 0 | 0 to 2, median 1 |
| C1_upper | Rubric C1, Configuration rationale (0 absent, 1 partial, 2 full), upper bound where the cell is kept as a range | number | 0 | 0 to 2, median 1 |
| C2_upper | Rubric C2, Alternatives considered (0 absent, 1 partial, 2 full), upper bound where the cell is kept as a range | number | 0 | 0 to 2, median 1 |
| D1_upper | Rubric D1, Analytical decision visibility (0 absent, 1 partial, 2 full), upper bound where the cell is kept as a range | number | 0 | 0 to 2, median 1 |
| D2_upper | Rubric D2, Acceptance or rejection logging (0 absent, 1 partial, 2 full), upper bound where the cell is kept as a range | number | 0 | 0 to 2, median 0 |
| D3_upper | Rubric D3, Iteration and selection transparency (0 absent, 1 partial, 2 full), upper bound where the cell is kept as a range | number | 0 | 0 to 2, median 1 |
| E1_upper | Rubric E1, Verification method (0 absent, 1 partial, 2 full), upper bound where the cell is kept as a range | number | 0 | 0 to 2, median 2 |
| E2_upper | Rubric E2, Error characterization (0 absent, 1 partial, 2 full), upper bound where the cell is kept as a range | number | 0 | 0 to 2, median 1 |
| F1_upper | Rubric F1, Output-to-claims pathway (0 absent, 1 partial, 2 full), upper bound where the cell is kept as a range | number | 0 | 0 to 2, median 1 |
| F2_upper | Rubric F2, Uncertainty and limitations of the AI contribution (0 absent, 1 partial, 2 full), upper bound where the cell is kept as a range | number | 0 | 0 to 2, median 1 |
| G1_upper | Rubric G1, Prompt disclosure (0 absent, 1 partial, 2 full), upper bound where the cell is kept as a range | number | 0 | 0 to 2, median 1 |
| G2_upper | Rubric G2, Output verification artifacts (0 absent, 1 partial, 2 full), upper bound where the cell is kept as a range | number | 0 | 0 to 2, median 1 |
| G3_upper | Rubric G3, Code and workflow artifacts (0 absent, 1 partial, 2 full), upper bound where the cell is kept as a range | number | 0 | 0 to 2, median 0 |
| cells_kept_as_range | cells where humans disagreed and no rule settled them | category | 0 | 0 75; 1 5; 3 4; 2 3; 5 2; 4 2; 6 1 |
| n_human_coders | human coders who scored the paper | category | 0 | 2 80; 3 12 |
| dim_A | Dimension A, Model identification: mean of its variables / 2 (0 to 1) | number | 0 | 0 to 1, median 0.333333 |
| dim_A_upper | Dimension A, Model identification: mean of its variables / 2 (0 to 1) | number | 0 | 0 to 1, median 0.5 |
| dim_B | Dimension B, Workflow transparency: mean of its variables / 2 (0 to 1) | number | 0 | 0.25 to 1, median 0.75 |
| dim_B_upper | Dimension B, Workflow transparency: mean of its variables / 2 (0 to 1) | number | 0 | 0.25 to 1, median 0.75 |
| dim_C | Dimension C, Configuration provenance: mean of its variables / 2 (0 to 1) | number | 0 | 0 to 1, median 0.5 |
| dim_C_upper | Dimension C, Configuration provenance: mean of its variables / 2 (0 to 1) | number | 0 | 0 to 1, median 0.5 |
| dim_D | Dimension D, Analytical decision provenance: mean of its variables / 2 (0 to 1) | number | 0 | 0 to 0.833333, median 0.333333 |
| dim_D_upper | Dimension D, Analytical decision provenance: mean of its variables / 2 (0 to 1) | number | 0 | 0 to 0.833333, median 0.333333 |
| dim_E | Dimension E, Evaluation provenance: mean of its variables / 2 (0 to 1) | number | 0 | 0 to 1, median 0.75 |
| dim_E_upper | Dimension E, Evaluation provenance: mean of its variables / 2 (0 to 1) | number | 0 | 0 to 1, median 0.75 |
| dim_F | Dimension F, Integration provenance: mean of its variables / 2 (0 to 1) | number | 0 | 0 to 1, median 0.5 |
| dim_F_upper | Dimension F, Integration provenance: mean of its variables / 2 (0 to 1) | number | 0 | 0 to 1, median 0.5 |
| dim_G | Dimension G, Reproducibility: mean of its variables / 2 (0 to 1) | number | 0 | 0 to 1, median 0.333333 |
| dim_G_upper | Dimension G, Reproducibility: mean of its variables / 2 (0 to 1) | number | 0 | 0 to 1, median 0.333333 |
| rubric_total | sum of the 17 scores (lower bound) | number | 0 | 4 to 31, median 17 |
| vp_venue_id | venue-policy chapter variable (CHAPTER_VARIABLES.md in lit_review/venue_policies) | text | 0 | 77 distinct |
| vp_venue_name | venue-policy chapter variable (CHAPTER_VARIABLES.md in lit_review/venue_policies) | text | 0 | 77 distinct |
| vp_venue_kind | venue-policy chapter variable (CHAPTER_VARIABLES.md in lit_review/venue_policies) | category | 0 | journal 63; proceedings 29 |
| vp_publisher | venue-policy chapter variable (CHAPTER_VARIABLES.md in lit_review/venue_policies) | text | 0 | 23 distinct |
| vp_policy_setter | venue-policy chapter variable (CHAPTER_VARIABLES.md in lit_review/venue_policies) | text | 0 | 23 distinct |
| vp_publication_date | venue-policy chapter variable (CHAPTER_VARIABLES.md in lit_review/venue_policies) | text | 0 | 81 distinct |
| vp_V1_policy_present | venue-policy chapter variable (CHAPTER_VARIABLES.md in lit_review/venue_policies) | category | 0 | disclosure rule 86; no policy text 4; unknown 2 |
| vp_V2_strongest_wording | venue-policy chapter variable (CHAPTER_VARIABLES.md in lit_review/venue_policies) | category | 6 | obligation 58; expectation 20; none 8 |
| vp_V2_strongest_wording_all_uses | venue-policy chapter variable (CHAPTER_VARIABLES.md in lit_review/venue_policies) | category | 6 | obligation 84; expectation 2 |
| vp_V3_scope_fit | venue-policy chapter variable (CHAPTER_VARIABLES.md in lit_review/venue_policies) | category | 6 | names the use 64; general wording only 14; does not cover the use 8 |
| vp_V4_items_asked | venue-policy chapter variable (CHAPTER_VARIABLES.md in lit_review/venue_policies) | number | 6 | 0 to 8, median 4 |
| vp_V4_items_asked_obligation | venue-policy chapter variable (CHAPTER_VARIABLES.md in lit_review/venue_policies) | number | 6 | 0 to 7, median 2.5 |
| vp_asked_disclose_use | strength with which the venue asks for item 'disclose_use' (blank: no policy) | category | 6 | obligation 58; expectation 19; not asked 9 |
| vp_asked_disclose_tool_name | strength with which the venue asks for item 'disclose_tool_name' (blank: no policy) | category | 6 | obligation 33; not asked 33; expectation 20 |
| vp_asked_disclose_version | strength with which the venue asks for item 'disclose_version' (blank: no policy) | category | 6 | not asked 70; expectation 9; obligation 7 |
| vp_asked_disclose_provider | strength with which the venue asks for item 'disclose_provider' (blank: no policy) | category | 6 | not asked 83; obligation 3 |
| vp_asked_disclose_purpose | strength with which the venue asks for item 'disclose_purpose' (blank: no policy) | category | 6 | obligation 39; not asked 25; expectation 22 |
| vp_asked_disclose_prompts | strength with which the venue asks for item 'disclose_prompts' (blank: no policy) | category | 6 | not asked 73; expectation 12; request 1 |
| vp_asked_disclose_date_of_use | strength with which the venue asks for item 'disclose_date_of_use' (blank: no policy) | category | 6 | not asked 85; obligation 1 |
| vp_asked_disclose_sections_affected | strength with which the venue asks for item 'disclose_sections_affected' (blank: no policy) | category | 6 | not asked 70; expectation 11; obligation 5 |
| vp_asked_disclose_verification | strength with which the venue asks for item 'disclose_verification' (blank: no policy) | category | 6 | not asked 78; expectation 7; obligation 1 |
| vp_asked_disclosure_location | strength with which the venue asks for item 'disclosure_location' (blank: no policy) | category | 6 | obligation 55; expectation 19; not asked 12 |
| vp_asked_declaration_statement | strength with which the venue asks for item 'declaration_statement' (blank: no policy) | category | 6 | not asked 70; obligation 8; expectation 8 |
| vp_gave_disclose_use | whether the paper gives the asked item 'disclose_use' (blank: not asked) | category | 15 | met 77 |
| vp_gave_disclose_tool_name | whether the paper gives the asked item 'disclose_tool_name' (blank: not asked) | category | 39 | met 48; partly met 5 |
| vp_gave_disclose_version | whether the paper gives the asked item 'disclose_version' (blank: not asked) | category | 76 | met 11; partly met 3; not met 2 |
| vp_gave_disclose_provider | whether the paper gives the asked item 'disclose_provider' (blank: not asked) | category | 89 | unclear 1; met 1; not met 1 |
| vp_gave_disclose_purpose | whether the paper gives the asked item 'disclose_purpose' (blank: not asked) | category | 31 | met 61 |
| vp_gave_disclose_prompts | whether the paper gives the asked item 'disclose_prompts' (blank: not asked) | category | 79 | partly met 8; met 4; not met 1 |
| vp_gave_disclose_date_of_use | whether the paper gives the asked item 'disclose_date_of_use' (blank: not asked) | category | 91 | not met 1 |
| vp_gave_disclose_sections_affected | whether the paper gives the asked item 'disclose_sections_affected' (blank: not asked) | category | 76 | met 16 |
| vp_gave_disclose_verification | whether the paper gives the asked item 'disclose_verification' (blank: not asked) | category | 84 | met 4; partly met 4 |
| vp_gave_disclosure_location | whether the paper gives the asked item 'disclosure_location' (blank: not asked) | category | 18 | met 74 |
| vp_gave_declaration_statement | whether the paper gives the asked item 'declaration_statement' (blank: not asked) | category | 76 | met 16 |
| vp_V5_pages_disagree | venue-policy chapter variable (CHAPTER_VARIABLES.md in lit_review/venue_policies) | category | 6 | yes 46; no 40 |
| vp_V5_consequence_stated | venue-policy chapter variable (CHAPTER_VARIABLES.md in lit_review/venue_policies) | category | 6 | no 50; yes 36 |
| vp_V5_defines_ai | venue-policy chapter variable (CHAPTER_VARIABLES.md in lit_review/venue_policies) | category | 6 | no 51; yes 35 |
| vp_V5_template_wording_given | venue-policy chapter variable (CHAPTER_VARIABLES.md in lit_review/venue_policies) | category | 6 | no 63; yes 23 |
| vp_V5_exempts_language_editing | venue-policy chapter variable (CHAPTER_VARIABLES.md in lit_review/venue_policies) | category | 6 | yes 48; no 38 |
| vp_V5_authors_responsible | venue-policy chapter variable (CHAPTER_VARIABLES.md in lit_review/venue_policies) | category | 6 | yes 72; no 14 |
| vp_P2_in_methods | venue-policy chapter variable (CHAPTER_VARIABLES.md in lit_review/venue_policies) | category | 0 | yes 91; no 1 |
| vp_P2_in_acknowledgments | venue-policy chapter variable (CHAPTER_VARIABLES.md in lit_review/venue_policies) | category | 0 | no 88; yes 4 |
| vp_P2_in_declaration_section | venue-policy chapter variable (CHAPTER_VARIABLES.md in lit_review/venue_policies) | category | 0 | no 84; yes 8 |
| vp_P1_reporting_items_full | venue-policy chapter variable (CHAPTER_VARIABLES.md in lit_review/venue_policies) | category | 0 | 5 22; 6 18; 3 14; 7 13; 4 12; 2 10; 8 2; 0 1 |
| vp_C1_compliance | venue-policy chapter variable (CHAPTER_VARIABLES.md in lit_review/venue_policies) | category | 0 | meets everything asked 59; meets obligations, misses softer requests 12; no disclosure requirement at any strength 8; misses an obligation 7; no policy text 4; unknown 2 |
| vp_C1_compliance_strict | venue-policy chapter variable (CHAPTER_VARIABLES.md in lit_review/venue_policies) | category | 0 | misses an obligation 35; meets everything asked 23; meets obligations, misses softer requests 20; no disclosure requirement at any strength 8; no policy text 4; unknown 2 |
| vp_C2_items_missed | venue-policy chapter variable (CHAPTER_VARIABLES.md in lit_review/venue_policies) | category | 73 | disclose_prompts(expectation) 4; disclose_tool_name(obligation) 3; disclose_prompts(expectation); disclose_version(expectation) 2; disclose_verification(imperative) 2; disclose_prompts(expectation (implied) [inline]) 2; disclose_prompts(request); disclose_tool_name(obligation); disclose_version(obligation) 1; disclose_date_of_use(obligation) 1; disclose_tool_name(obligation); disclose_version(obligation) 1; disclose_verification(expectation); disclose_verification(imperative); disclose_verification(request) 1; disclose_verification(expectation); disclose_verification(request); disclose_verification(template field (lead-in is a polite directive) [inline]) 1; disclose_provider(expectation); disclose_provider(obligation); disclose_version(expectation); disclose_version(obligation) 1 |
| vp_gave_strict_disclosure_location | whether the paper gives the asked item 'strict_disclosure_location' (blank: not asked) | category | 18 | not met 27; met 20; partly met 20; not assessable 7 |
| vp_gave_strict_declaration_statement | whether the paper gives the asked item 'strict_declaration_statement' (blank: not asked) | category | 76 | not met 15; met 1 |
| vp_C4_robust | venue-policy chapter variable (CHAPTER_VARIABLES.md in lit_review/venue_policies) | category | 0 | yes 67; no 25 |
| vp_C4_categories_across_readings | venue-policy chapter variable (CHAPTER_VARIABLES.md in lit_review/venue_policies) | category | 0 | meets everything asked 45; meets everything asked / no disclosure requirement at any strength 20; meets obligations, misses softer requests 10; misses an obligation 6; no policy text 4; misses an obligation / no disclosure requirement at any strength 2; unknown 2; meets everything asked / meets obligations, misses softer requests 2; meets everything asked / misses an obligation 1 |
| vp_C5_compliance_at_received | venue-policy chapter variable (CHAPTER_VARIABLES.md in lit_review/venue_policies) | category | 0 | meets everything asked 50; date not printed 32; misses an obligation 6; meets obligations, misses softer requests 3; no policy text 1 |
| vp_C5_changed_since_received | venue-policy chapter variable (CHAPTER_VARIABLES.md in lit_review/venue_policies) | category | 0 | same 56; date not printed 32; different 4 |
| vp_G4a | venue-policy chapter variable (CHAPTER_VARIABLES.md in lit_review/venue_policies) | category | 0 | 2 74; 1 12; 0 4; unknown 2 |
| vp_G4a_must_only | venue-policy chapter variable (CHAPTER_VARIABLES.md in lit_review/venue_policies) | category | 0 | 2 51; 1 35; 0 4; unknown 2 |
| vp_G4b | venue-policy chapter variable (CHAPTER_VARIABLES.md in lit_review/venue_policies) | category | 4 | 1 45; 2 34; 0 7; unknown 2 |
| vp_G4b_crosswalk | venue-policy chapter variable (CHAPTER_VARIABLES.md in lit_review/venue_policies) | category | 4 | 2 68; 1 11; 0 7; unknown 2 |
| vp_G4b_should_counts | venue-policy chapter variable (CHAPTER_VARIABLES.md in lit_review/venue_policies) | category | 4 | 2 52; 0 19; 1 15; unknown 2 |
| vp_G4a_human | venue-policy chapter variable (CHAPTER_VARIABLES.md in lit_review/venue_policies) | number | 64 | 0 to 2, median 2 |
| vp_G4b_human | venue-policy chapter variable (CHAPTER_VARIABLES.md in lit_review/venue_policies) | number | 65 | 0 to 2, median 1 |
| vp_C3_placement_as_asked | venue-policy chapter variable (CHAPTER_VARIABLES.md in lit_review/venue_policies) | category | 6 | not as asked 51; as asked 16; no placement rule 12; cannot tell 7 |
| vq_n_versions_in_force | extra venue-policy question (lit_review/venue_policies/data/library/extra_questions) | category | 0 | 3 28; 5 15; 2 8; 1 8; 4 7; 7 7; 6 6; 0 5; 8 4; 10 3; 11 1 |
| vq_which_outputs | extra venue-policy question (lit_review/venue_policies/data/library/extra_questions) | category | 6 | no 39; specific outputs or decisions 28; parts or sections only 19 |
| vq_which_outputs_research_scope | extra venue-policy question (lit_review/venue_policies/data/library/extra_questions) | category | 6 | no 52; parts or sections only 19; specific outputs or decisions 15 |
| vq_fate_of_outputs | extra venue-policy question (lit_review/venue_policies/data/library/extra_questions) | category | 6 | no 77; yes 9 |
| vq_human_role | extra venue-policy question (lit_review/venue_policies/data/library/extra_questions) | category | 6 | no 81; yes 5 |
| vq_records | extra venue-policy question (lit_review/venue_policies/data/library/extra_questions) | category | 6 | no 60; yes 26 |
| vq_limitations | extra venue-policy question (lit_review/venue_policies/data/library/extra_questions) | category | 6 | no 85; yes 1 |
| vq_consequence | extra venue-policy question (lit_review/venue_policies/data/library/extra_questions) | category | 6 | no 71; yes 15 |
| vq_venue_checks | extra venue-policy question (lit_review/venue_policies/data/library/extra_questions) | category | 6 | yes 45; no 41 |
| vq_guidance | extra venue-policy question (lit_review/venue_policies/data/library/extra_questions) | category | 6 | no 46; yes 40 |
| vq_which_outputs_beyond_images | extra venue-policy question (lit_review/venue_policies/data/library/extra_questions) | category | 6 | no 63; parts or sections only 19; specific outputs or decisions 4 |
| vq_which_outputs_names_decisions | extra venue-policy question (lit_review/venue_policies/data/library/extra_questions) | category | 6 | no 86 |
| vq_n_pages_with_ai_clauses | extra venue-policy question (lit_review/venue_policies/data/library/extra_questions) | category | 0 | 3 23; 5 20; 4 13; 2 10; 6 8; 1 7; 0 7; 9 2; 10 1; 11 1 |
| vq_pages_strength_differs_topics | extra venue-policy question (lit_review/venue_policies/data/library/extra_questions) | category | 0 | 0 52; 3 10; 4 9; 1 5; 8 5; 7 5; 5 2; 9 2; 6 1; 2 1 |
| vq_pages_place_differs | extra venue-policy question (lit_review/venue_policies/data/library/extra_questions) | category | 0 | no 85; yes 7 |
| vq_pages_one_page_only_topics | extra venue-policy question (lit_review/venue_policies/data/library/extra_questions) | category | 0 | 0 54; 4 16; 5 10; 1 10; 3 2 |
| mr_pipeline | which reading pipeline is counted (claude or openai); assigned by a seeded draw | category | 0 | claude 47; openai 45 |
| mr_prompt_has_content | the paper gives at least an example, an excerpt or the whole prompt | category | 0 | True 72; False 20 |
| mr_prompt_form | form of the fullest prompt: text, image, text_not_extractable, video_or_app, not_retrievable, or no_content | category | 0 | text 54; no_content 20; image 17; text_not_extractable 1 |
| mr_prompt_mechanism | blocking mechanism of the fullest prompt: M1 image, M2 does not extract, M3 non-text, M4 not retrievable; blank when text or no content | category | 74 | M1 17; M2 1 |
| mr_prompt_role | paper metadata (combined_usable_papers.csv) | category | 20 | own 60; example 12 |
| mr_prompt_human_checked | paper metadata (combined_usable_papers.csv) | category | 0 | False 87; True 5 |
| mr_prompt_blocked_own | paper metadata (combined_usable_papers.csv) | category | 0 | False 80; True 12 |
| mr_output_has_content | the paper gives at least an example, an excerpt or the whole output | category | 0 | True 68; False 24 |
| mr_output_form | form of the fullest output: text, image, text_not_extractable, video_or_app, not_retrievable, or no_content | category | 0 | text 46; no_content 24; image 20; text_not_extractable 2 |
| mr_output_mechanism | blocking mechanism of the fullest output: M1 image, M2 does not extract, M3 non-text, M4 not retrievable; blank when text or no content | category | 70 | M1 20; M2 2 |
| mr_output_role | paper metadata (combined_usable_papers.csv) | category | 24 | own 56; example 11; not_ai 1 |
| mr_output_human_checked | paper metadata (combined_usable_papers.csv) | category | 0 | False 85; True 7 |
| mr_output_blocked_own | paper metadata (combined_usable_papers.csv) | category | 0 | False 78; True 14 |
| mr_code_has_content | the paper gives at least an example, an excerpt or the whole code | category | 0 | False 64; True 28 |
| mr_code_form | form of the fullest code: text, image, text_not_extractable, video_or_app, not_retrievable, or no_content | category | 0 | no_content 64; text 26; text_not_extractable 1; image 1 |
| mr_code_mechanism | blocking mechanism of the fullest code: M1 image, M2 does not extract, M3 non-text, M4 not retrievable; blank when text or no content | category | 90 | M2 1; M1 1 |
| mr_code_role | paper metadata (combined_usable_papers.csv) | category | 64 | own 28 |
| mr_code_human_checked | paper metadata (combined_usable_papers.csv) | category | 0 | False 92 |
| mr_code_blocked_own | paper metadata (combined_usable_papers.csv) | category | 0 | False 90; True 2 |
| mr_settings_has_content | the paper gives at least an example, an excerpt or the whole settings | category | 0 | True 84; False 8 |
| mr_settings_form | form of the fullest settings: text, image, text_not_extractable, video_or_app, not_retrievable, or no_content | category | 0 | text 82; no_content 8; image 2 |
| mr_settings_mechanism | blocking mechanism of the fullest settings: M1 image, M2 does not extract, M3 non-text, M4 not retrievable; blank when text or no content | category | 90 | M1 2 |
| mr_settings_role | paper metadata (combined_usable_papers.csv) | category | 8 | own 84 |
| mr_settings_human_checked | paper metadata (combined_usable_papers.csv) | category | 0 | False 92 |
| mr_settings_blocked_own | paper metadata (combined_usable_papers.csv) | category | 0 | False 90; True 2 |
| mr_narrow | some part of the study's own record (prompts, outputs, code, settings it used) has its fullest version inside an image or in text that does not extract intact (M1 or M2); human-check answers applied | category | 0 | False 71; True 21 |
| mr_broad | some part of the study's own record is blocked by any mechanism (M1 to M4) | category | 0 | False 71; True 21 |
| mr_narrow_incl_examples | as mr_narrow, counting illustrative examples too | category | 0 | False 62; True 30 |
| mr_broad_incl_examples | as mr_broad, counting illustrative examples too | category | 0 | False 62; True 30 |
| mr_example_only | the paper's only blocked parts are illustrative examples | category | 0 | False 83; True 9 |
| mr_any_place_narrow | some place a part appears is M1 or M2, even if the part is text elsewhere | category | 0 | True 62; False 30 |
| mr_any_place_broad | some place a part appears is blocked by any mechanism | category | 0 | True 64; False 28 |
| mr_n_parts_with_content | parts (of prompt, output, code, settings) with content to read | category | 0 | 3 37; 4 23; 2 19; 1 11; 0 2 |
| mr_n_parts_with_own_content | parts with at least an excerpt of the study's own record | category | 0 | 3 34; 1 22; 4 20; 2 12; 0 4 |
| mr_n_parts_blocked | parts of the study's own record whose fullest version is blocked | category | 0 | 0 71; 1 14; 2 5; 3 2 |
| pk_main_pages | what the reading packet held (bundle manifest) | number | 0 | 4 to 72, median 15.5 |
| pk_main_chars | what the reading packet held (bundle manifest) | number | 0 | 15437 to 143237, median 64650 |
| pk_main_images | what the reading packet held (bundle manifest) | number | 0 | 0 to 221, median 11.5 |
| pk_pages_rendered | what the reading packet held (bundle manifest) | number | 0 | 2 to 45, median 10 |
| pk_supplements | what the reading packet held (bundle manifest) | category | 0 | 0 65; 1 17; 2 5; 3 2; 9 1; 18 1; 8 1 |
| pk_repos_linked | what the reading packet held (bundle manifest) | category | 0 | 0 43; 1 26; 2 13; 3 6; 5 2; 4 2 |
| pk_repos_retrieved | what the reading packet held (bundle manifest) | category | 0 | 0 47; 1 28; 2 13; 3 2; 5 1; 4 1 |
| pk_own_links | what the reading packet held (bundle manifest) | category | 0 | 0 55; 1 34; 3 2; 2 1 |
| pk_repo_text_cut | what the reading packet held (bundle manifest) | category | 0 | False 62; True 30 |
| pk_images_per_page | pictures per main-text page | number | 0 | 0 to 20.0909, median 0.718254 |
| au_team_size | author or citation covariate (author_metrics snapshot 2026-09-08); blank when not covered | number | 42 | 1 to 11, median 4 |
| au_single_author | author or citation covariate (author_metrics snapshot 2026-09-08); blank when not covered | number | 42 | 0 to 1, median 0 |
| au_n_institutions | author or citation covariate (author_metrics snapshot 2026-09-08); blank when not covered | number | 42 | 0 to 7, median 2 |
| au_n_countries | author or citation covariate (author_metrics snapshot 2026-09-08); blank when not covered | number | 42 | 0 to 2, median 1 |
| au_is_international | author or citation covariate (author_metrics snapshot 2026-09-08); blank when not covered | number | 42 | 0 to 1, median 0 |
| au_share_early_career | author or citation covariate (author_metrics snapshot 2026-09-08); blank when not covered | number | 42 | 0 to 1, median 0.25 |
| au_share_senior | author or citation covariate (author_metrics snapshot 2026-09-08); blank when not covered | number | 42 | 0 to 1, median 0.4143 |
| au_any_author_h_ge_20 | author or citation covariate (author_metrics snapshot 2026-09-08); blank when not covered | number | 42 | 0 to 1, median 1 |
| au_any_cs_ai_author | author or citation covariate (author_metrics snapshot 2026-09-08); blank when not covered | number | 42 | 0 to 1, median 0.5 |
| au_any_company_author | author or citation covariate (author_metrics snapshot 2026-09-08); blank when not covered | number | 42 | 0 to 1, median 0 |
| au_any_government_author | author or citation covariate (author_metrics snapshot 2026-09-08); blank when not covered | number | 42 | 0 to 1, median 0 |
| au_first_author_country | author or citation covariate (author_metrics snapshot 2026-09-08); blank when not covered | text | 43 | 23 distinct |
| au_first_author_home_field | author or citation covariate (author_metrics snapshot 2026-09-08); blank when not covered | category | 50 | Computer Science 13; Engineering 9; Environmental Science 7; Social Sciences 4; Psychology 2; Medicine 2; Materials Science 2; Biochemistry, Genetics and Molecular Biology 1; Economics, Econometrics and Finance 1; Agricultural and Biological Sciences 1 |
| au_h_index_at_pub_max | author or citation covariate (author_metrics snapshot 2026-09-08); blank when not covered | number | 43 | 0 to 86, median 18 |
| au_h_index_at_pub_first | author or citation covariate (author_metrics snapshot 2026-09-08); blank when not covered | number | 49 | 0 to 24, median 1 |
| au_h_index_at_pub_last | author or citation covariate (author_metrics snapshot 2026-09-08); blank when not covered | number | 49 | 0 to 86, median 10 |
| au_career_age_at_publication_last | author or citation covariate (author_metrics snapshot 2026-09-08); blank when not covered | number | 50 | 0 to 43, median 17 |
| au_has_funding | author or citation covariate (author_metrics snapshot 2026-09-08); blank when not covered | number | 42 | 0 to 1, median 1 |
| au_fwci | author or citation covariate (author_metrics snapshot 2026-09-08); blank when not covered | number | 43 | 0 to 52.0545, median 3.2785 |
| au_cited_by_openalex | author or citation covariate (author_metrics snapshot 2026-09-08); blank when not covered | number | 42 | 0 to 47, median 2 |
| au_venue_h_index | author or citation covariate (author_metrics snapshot 2026-09-08); blank when not covered | number | 52 | 14 to 716, median 141.5 |
| au_primary_field | author or citation covariate (author_metrics snapshot 2026-09-08); blank when not covered | category | 42 | Computer Science 15; Environmental Science 11; Social Sciences 11; Engineering 6; Medicine 4; Earth and Planetary Sciences 1; Materials Science 1; Business, Management and Accounting 1 |
| au_primary_domain | author or citation covariate (author_metrics snapshot 2026-09-08); blank when not covered | category | 42 | Physical Sciences 34; Social Sciences 12; Health Sciences 4 |
| au_covered | the paper is in the author-metrics analysis (first cohort and paywalled supplement) | category | 0 | True 50; False 42 |
