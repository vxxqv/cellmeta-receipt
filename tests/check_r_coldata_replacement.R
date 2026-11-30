source("integrations/replace_r_coldata.R")

assert_error <- function(pattern, expression) {
  result <- tryCatch(force(expression), error = identity)
  stopifnot(inherits(result, "error"), grepl(pattern, conditionMessage(result), fixed = TRUE))
}

ids <- c("001", "01", "1", "sp\u00f6t")
incoming_order <- c(4L, 1L, 3L, 2L)
grade <- ordered(c("low", NA, "high", "low"), levels = c("low", "high", "unused"))
note <- c("NA", NA_character_, "", "001")
ordinal <- c(1L, NA_integer_, 0L, 2L)
replacement <- S4Vectors::DataFrame(
  grade = grade[incoming_order],
  note = note[incoming_order],
  ordinal = ordinal[incoming_order],
  row.names = ids[incoming_order]
)

dense <- matrix(c(1L, 2L, 0L, 4L, 5L, 6L, 0L, 8L), nrow = 2L,
                dimnames = list(c("feature-a", "feature-b"), ids))
sparse <- Matrix::Matrix(dense, sparse = TRUE)
original_metadata <- S4Vectors::DataFrame(previous = seq_along(ids), row.names = ids)
experiment <- SummarizedExperiment::SummarizedExperiment(
  assays = list(dense = dense, sparse = sparse),
  colData = original_metadata,
  rowData = S4Vectors::DataFrame(feature_group = c(1L, 2L)),
  metadata = list(provenance = "synthetic")
)

storage_bytes <- function(object) {
  serialize(SummarizedExperiment::assays(object, withDimnames = FALSE), NULL)
}

check_replacement <- function(before, after) {
  assigned <- SummarizedExperiment::colData(after)
  stopifnot(
    identical(class(after), class(before)),
    identical(dimnames(after), dimnames(before)),
    identical(rownames(assigned), ids),
    identical(names(assigned), c("grade", "note", "ordinal")),
    identical(assigned$grade, grade),
    identical(assigned$note, note),
    identical(assigned$ordinal, ordinal),
    identical(storage_bytes(after), storage_bytes(before)),
    identical(SummarizedExperiment::assays(after), SummarizedExperiment::assays(before)),
    identical(SummarizedExperiment::rowData(after), SummarizedExperiment::rowData(before)),
    identical(S4Vectors::metadata(after), S4Vectors::metadata(before))
  )
}

aligned <- cellmeta_replace_coldata(experiment, replacement)
check_replacement(experiment, aligned)
stopifnot(identical(cellmeta_replace_coldata(aligned, SummarizedExperiment::colData(aligned)), aligned))
stopifnot(identical(rownames(replacement), ids[incoming_order]))

sce <- SingleCellExperiment::SingleCellExperiment(
  assays = list(dense = dense, sparse = sparse),
  colData = original_metadata,
  reducedDims = list(toy = matrix(seq_len(8L), nrow = 4L)),
  altExps = list(toy = experiment)
)
sce <- SingleCellExperiment::`colLabels<-`(sce, value = factor(c("A", "A", "B", "A")))
sce <- SingleCellExperiment::`sizeFactors<-`(sce, value = c(1, 2, 3, 4))
updated_sce <- cellmeta_replace_coldata(sce, replacement)
check_replacement(sce, updated_sce)
stopifnot(
  identical(SingleCellExperiment::reducedDims(sce), SingleCellExperiment::reducedDims(updated_sce)),
  identical(SingleCellExperiment::altExps(sce), SingleCellExperiment::altExps(updated_sce)),
  is.null(SingleCellExperiment::colLabels(updated_sce)),
  is.null(SingleCellExperiment::sizeFactors(updated_sce))
)

# Native getters continue to read these fields when the explicit replacement includes them.
replacement_with_labels <- replacement
replacement_with_labels$label <- SingleCellExperiment::colLabels(sce)[incoming_order]
replacement_with_labels$sizeFactor <- SingleCellExperiment::sizeFactors(sce)[incoming_order]
updated_labeled_sce <- cellmeta_replace_coldata(sce, replacement_with_labels)
stopifnot(
  identical(SingleCellExperiment::colLabels(sce), SingleCellExperiment::colLabels(updated_labeled_sce)),
  identical(SingleCellExperiment::sizeFactors(sce), SingleCellExperiment::sizeFactors(updated_labeled_sce))
)

make_replacement <- function(ids) {
  S4Vectors::DataFrame(value = seq_along(ids), row.names = ids)
}

assert_error("Expected a SummarizedExperiment", cellmeta_replace_coldata(dense, replacement))
assert_error("native S4Vectors DataFrame", cellmeta_replace_coldata(experiment, as.data.frame(replacement)))
assert_error(
  "Replacement must have nonblank observation IDs",
  cellmeta_replace_coldata(experiment, S4Vectors::DataFrame(value = seq_along(ids)))
)
assert_error(
  "Replacement must have nonblank observation IDs",
  cellmeta_replace_coldata(experiment, make_replacement(c(" ", ids[-1L])))
)
assert_error(
  "Replacement must have nonblank observation IDs",
  cellmeta_replace_coldata(experiment, make_replacement(c("00\t1", ids[-1L])))
)
assert_error("Replacement has duplicate observation IDs",
             cellmeta_replace_coldata(experiment, make_replacement(ids[c(1L, 1L, 3L, 4L)])))
assert_error("1 missing, 0 extra", cellmeta_replace_coldata(experiment, make_replacement(ids[-1L])))
assert_error("0 missing, 1 extra", cellmeta_replace_coldata(experiment, make_replacement(c(ids, "none"))))
assert_error("1 missing, 1 extra", cellmeta_replace_coldata(experiment, make_replacement(c("001 ", ids[-1L]))))

unnamed <- SummarizedExperiment::SummarizedExperiment(assays = list(toy = unname(dense)))
assert_error("Experiment must have nonblank observation IDs", cellmeta_replace_coldata(unnamed, replacement))
duplicated <- SummarizedExperiment::SummarizedExperiment(colData = make_replacement(ids[c(1L, 1L, 3L, 4L)]))
assert_error("Experiment has duplicate observation IDs", cellmeta_replace_coldata(duplicated, replacement))
stopifnot(identical(SummarizedExperiment::colData(experiment), original_metadata))

empty <- SummarizedExperiment::SummarizedExperiment(assays = list(toy = matrix(integer(), 1L, 0L)))
empty_table <- S4Vectors::DataFrame(grade = grade[FALSE])
updated_empty <- cellmeta_replace_coldata(empty, empty_table)
stopifnot(
  identical(SummarizedExperiment::colData(updated_empty), empty_table),
  identical(storage_bytes(updated_empty), storage_bytes(empty))
)

cat("Native R metadata replacement passed with SummarizedExperiment ",
    as.character(packageVersion("SummarizedExperiment")),
    " and SingleCellExperiment ", as.character(packageVersion("SingleCellExperiment")), ".\n", sep = "")
