#!/usr/bin/env Rscript
# ----------------------------------------------------------------------------
# What:    Run MungeSumstats runs (a) and (b) on the Howard extract with every parameter explicit.
# Inputs:  GWAS_BUILD_HOWARD_INPUT; the isolated R library (R_LIBS_USER)
# Outputs: results/baselines/ (MSS output TSVs, per-run log folders, step2_driver.log)
# Listed in docs/SCRIPTS.md (gwas-agentic-ai-suite).
# ----------------------------------------------------------------------------

main <- function() {
  input_path <- Sys.getenv("GWAS_BUILD_HOWARD_INPUT")
  if (!nzchar(input_path)) stop("GWAS_BUILD_HOWARD_INPUT is not set; source setup_env.sh")
  output_root <- "results/baselines"
  driver_log <- file.path(output_root, "step2_driver.log")

  dir.create(output_root, recursive = TRUE, showWarnings = FALSE)
  log_connection <- file(driver_log, open = "wt")
  sink(log_connection, type = "output", split = TRUE)
  sink(log_connection, type = "message")
  on.exit({
    sink(type = "message")
    sink(type = "output")
    close(log_connection)
  }, add = TRUE)

  cat("STEP2_START=", format(Sys.time(), "%Y-%m-%dT%H:%M:%S%z"), "\n", sep = "")
  cat("INPUT=", input_path, "\n", sep = "")
  cat("MUNGESUMSTATS_VERSION=", as.character(packageVersion("MungeSumstats")), "\n", sep = "")

  data("sumstatsColHeaders", package = "MungeSumstats", envir = environment())
  mapping_file <- sumstatsColHeaders
  stopifnot(
    sum(mapping_file$Uncorrected == "A1") == 1L,
    sum(mapping_file$Uncorrected == "A2") == 1L
  )
  mapping_file$Corrected[mapping_file$Uncorrected == "A1"] <- "A2"
  mapping_file$Corrected[mapping_file$Uncorrected == "A2"] <- "A1"
  cat("ALLELE_MAPPING=input_A1:MSS_A2(effect),input_A2:MSS_A1(non-effect)\n")

  run_one <- function(run_id, strand_ambig_filter) {
    save_path <- file.path(output_root, paste0(run_id, ".tsv"))
    log_folder <- file.path(output_root, paste0(run_id, "_logs"))
    dir.create(log_folder, recursive = TRUE, showWarnings = FALSE)

    cat("RUN_START=", run_id, " ", format(Sys.time(), "%Y-%m-%dT%H:%M:%S%z"), "\n", sep = "")
    started <- proc.time()[["elapsed"]]
    result <- MungeSumstats::format_sumstats(
      path = input_path,
      ref_genome = "GRCh37",
      convert_ref_genome = NULL,
      chain_source = "ensembl",
      convert_small_p = TRUE,
      convert_large_p = TRUE,
      convert_neg_p = TRUE,
      compute_z = FALSE,
      force_new_z = FALSE,
      compute_n = 0L,
      convert_n_int = TRUE,
      impute_beta = FALSE,
      es_is_beta = TRUE,
      impute_se = FALSE,
      analysis_trait = NULL,
      ignore_multi_trait = FALSE,
      INFO_filter = 0.9,
      FRQ_filter = 0,
      pos_se = TRUE,
      effect_columns_nonzero = FALSE,
      N_std = 5,
      N_dropNA = TRUE,
      chr_style = "Ensembl",
      rmv_chr = c("X", "Y", "MT"),
      on_ref_genome = TRUE,
      infer_eff_direction = TRUE,
      strand_ambig_filter = strand_ambig_filter,
      allele_flip_check = TRUE,
      allele_flip_drop = TRUE,
      allele_flip_z = TRUE,
      allele_flip_frq = TRUE,
      bi_allelic_filter = TRUE,
      flip_frq_as_biallelic = FALSE,
      snp_ids_are_rs_ids = TRUE,
      remove_multi_rs_snp = FALSE,
      frq_is_maf = TRUE,
      indels = TRUE,
      drop_indels = FALSE,
      dbSNP = 155,
      check_dups = TRUE,
      sort_coordinates = TRUE,
      nThread = 1L,
      save_path = save_path,
      write_vcf = FALSE,
      tabix_index = FALSE,
      return_data = FALSE,
      return_format = "data.table",
      ldsc_format = FALSE,
      save_format = NULL,
      log_folder_ind = TRUE,
      log_mungesumstats_msgs = TRUE,
      log_folder = log_folder,
      imputation_ind = FALSE,
      force_new = TRUE,
      mapping_file = mapping_file,
      rmv_chrPrefix = NULL
    )
    elapsed <- proc.time()[["elapsed"]] - started
    cat("RUN_RESULT=", paste(result, collapse = ","), "\n", sep = "")
    cat("RUN_END=", run_id, " ", format(Sys.time(), "%Y-%m-%dT%H:%M:%S%z"),
        " ELAPSED_SECONDS=", sprintf("%.3f", elapsed), "\n", sep = "")
    invisible(result)
  }

  run_one("howard_mss_strand_ambig_false", FALSE)
  run_one("howard_mss_strand_ambig_true", TRUE)
  cat("SESSION_INFO\n")
  print(sessionInfo())
  cat("STEP2_END=", format(Sys.time(), "%Y-%m-%dT%H:%M:%S%z"), "\n", sep = "")
}

main()
