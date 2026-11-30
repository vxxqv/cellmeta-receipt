# Source this file and call the helper on a trusted, already-open experiment.
cellmeta_replace_coldata <- function(object, replacement) {
  if (!methods::is(object, "SummarizedExperiment")) {
    stop("Expected a SummarizedExperiment or SingleCellExperiment", call. = FALSE)
  }
  if (!methods::is(replacement, "DataFrame")) {
    stop("Replacement must be a native S4Vectors DataFrame with observation IDs as row names", call. = FALSE)
  }

  check_ids <- function(ids, size, label) {
    if (size == 0L && is.null(ids)) return(character())
    if (!is.character(ids) || length(ids) != size || anyNA(ids) ||
        any(!nzchar(trimws(ids))) || any(grepl("[[:cntrl:]]", ids))) {
      stop(label, " must have nonblank observation IDs without control characters", call. = FALSE)
    }
    if (anyDuplicated(ids)) {
      stop(label, " has duplicate observation IDs", call. = FALSE)
    }
    ids
  }

  target_ids <- check_ids(colnames(object), ncol(object), "Experiment")
  replacement_ids <- check_ids(rownames(replacement), nrow(replacement), "Replacement")
  positions <- match(target_ids, replacement_ids)
  missing <- sum(is.na(positions))
  extra <- length(replacement_ids) - (length(target_ids) - missing)
  if (missing || extra) {
    stop(sprintf("Replacement observation IDs differ from the experiment (%d missing, %d extra)", missing, extra),
         call. = FALSE)
  }

  if (!identical(positions, seq_along(target_ids))) {
    replacement <- replacement[positions, , drop = FALSE]
  }
  SummarizedExperiment::`colData<-`(object, value = replacement)
}
