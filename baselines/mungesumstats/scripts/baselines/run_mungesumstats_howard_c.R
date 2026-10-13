#!/usr/bin/env Rscript
# ----------------------------------------------------------------------------
# What:    Diagnostic MungeSumstats run (c): as run (a) but with infer_eff_direction = FALSE.
# Inputs:  GWAS_BUILD_HOWARD_INPUT; the isolated R library (R_LIBS_USER)
# Outputs: results/baselines/howard_mss_diagnostic_c.tsv and its log folder
# Listed in docs/SCRIPTS.md (gwas-agentic-ai-suite).
# ----------------------------------------------------------------------------

input_path <- Sys.getenv("GWAS_BUILD_HOWARD_INPUT")
if (!nzchar(input_path)) stop("GWAS_BUILD_HOWARD_INPUT is not set; source setup_env.sh")
output_root <- "results/baselines"
dir.create(output_root, recursive = TRUE, showWarnings = FALSE)
log_folder <- file.path(output_root, "howard_mss_diagnostic_c_logs")
dir.create(log_folder, recursive = TRUE, showWarnings = FALSE)
data("sumstatsColHeaders", package = "MungeSumstats", envir = environment())
mapping_file <- sumstatsColHeaders
mapping_file$Corrected[mapping_file$Uncorrected == "A1"] <- "A2"
mapping_file$Corrected[mapping_file$Uncorrected == "A2"] <- "A1"

MungeSumstats::format_sumstats(
  path = input_path, ref_genome = "GRCh37", convert_ref_genome = NULL,
  chain_source = "ensembl", convert_small_p = TRUE, convert_large_p = TRUE,
  convert_neg_p = TRUE, compute_z = FALSE, force_new_z = FALSE,
  compute_n = 0L, convert_n_int = TRUE, impute_beta = FALSE, es_is_beta = TRUE,
  impute_se = FALSE, analysis_trait = NULL, ignore_multi_trait = FALSE,
  INFO_filter = 0.9, FRQ_filter = 0, pos_se = TRUE,
  effect_columns_nonzero = FALSE, N_std = 5, N_dropNA = TRUE,
  chr_style = "Ensembl", rmv_chr = c("X", "Y", "MT"), on_ref_genome = TRUE,
  infer_eff_direction = FALSE, strand_ambig_filter = FALSE,
  allele_flip_check = TRUE, allele_flip_drop = TRUE, allele_flip_z = TRUE,
  allele_flip_frq = TRUE, bi_allelic_filter = TRUE,
  flip_frq_as_biallelic = FALSE, snp_ids_are_rs_ids = TRUE,
  remove_multi_rs_snp = FALSE, frq_is_maf = TRUE, indels = TRUE,
  drop_indels = FALSE, dbSNP = 155, check_dups = TRUE, sort_coordinates = TRUE,
  nThread = 1L, save_path = file.path(output_root, "howard_mss_diagnostic_c.tsv"),
  write_vcf = FALSE, tabix_index = FALSE, return_data = FALSE,
  return_format = "data.table", ldsc_format = FALSE, save_format = NULL,
  log_folder_ind = TRUE, log_mungesumstats_msgs = TRUE, log_folder = log_folder,
  imputation_ind = FALSE, force_new = TRUE, mapping_file = mapping_file,
  rmv_chrPrefix = NULL
)
