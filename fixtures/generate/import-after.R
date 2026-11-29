# Run in this folder with Rscript --vanilla import-after.R.
suppressPackageStartupMessages(library(SummarizedExperiment))

native_object <- function(frame) {
  rownames(frame) <- frame$cell_id
  frame$cell_id <- NULL
  SummarizedExperiment(colData = S4Vectors::DataFrame(frame, check.names = FALSE))
}

schema <- read.delim("before.schema.tsv", colClasses = "character", check.names = FALSE,
                     na.strings = NULL)
values <- read.delim("before.values.tsv", colClasses = "character", check.names = FALSE,
                     na.strings = NULL)
control_frame <- data.frame(cell_id = values$cell_id)
for (i in seq_len(nrow(schema))) {
  column <- schema$column[i]
  row_values <- values[[column]]
  missing <- row_values == "m:"
  stopifnot(all(missing | startsWith(row_values, "v:")))
  decoded <- substring(row_values, 3L)
  decoded[missing] <- NA_character_
  control_frame[[column]] <- switch(schema$kind[i],
    category = factor(decoded, levels = strsplit(schema$levels[i], "|", fixed = TRUE)[[1]],
                      ordered = schema$ordered[i] == "true"),
    boolean = as.logical(decoded),
    string = decoded
  )
}
control <- native_object(control_frame[rev(seq_len(nrow(control_frame))), , drop = FALSE])

# Observe the actual defaults of a flat TSV import with an NA sentinel.
flat_frame <- read.delim("metadata-flat.tsv", check.names = FALSE, na.strings = "NA",
                         stringsAsFactors = FALSE)
flat <- native_object(flat_frame)

# Replay the factor-level assignment pattern from zellkonverter #122 using
# the native AnnData category codes. This is a controlled historical replay.
code_table <- read.delim("category-codes.tsv", check.names = FALSE)
codes <- setNames(code_table$grade_code, code_table$cell_id)[control_frame$cell_id]
codes[codes == -1L] <- NA_integer_
legacy_grade <- factor(codes)
levels(legacy_grade) <- levels(control_frame$grade)
legacy_frame <- control_frame
legacy_frame$grade <- legacy_grade
legacy <- native_object(legacy_frame)

write_snapshot <- function(prefix, object) {
  stopifnot(identical(dim(object), c(0L, 4L)), length(assays(object)) == 0L)
  artifact <- paste0(prefix, ".rds")
  saveRDS(object, artifact)
  stored <- readRDS(artifact)
  stopifnot(identical(stored, object))
  meta <- as.data.frame(colData(stored))
  schema_rows <- do.call(rbind, lapply(names(meta), function(column) {
    value <- meta[[column]]
    kind <- if (is.factor(value)) "category" else if (is.logical(value)) "boolean" else if (is.integer(value)) "integer" else "string"
    c(column, kind, if (is.factor(value)) tolower(as.character(is.ordered(value))) else "",
      if (is.factor(value)) paste(levels(value), collapse = "|") else "")
  }))
  colnames(schema_rows) <- c("column", "kind", "ordered", "levels")
  table <- data.frame(cell_id = colnames(stored))
  for (column in names(meta)) {
    value <- meta[[column]]
    rendered <- if (is.logical(value)) tolower(as.character(value)) else as.character(value)
    table[[column]] <- ifelse(is.na(value), "m:", paste0("v:", rendered))
  }
  write.table(schema_rows, paste0(prefix, ".schema.tsv"), sep = "\t", quote = FALSE, row.names = FALSE)
  write.table(table, paste0(prefix, ".values.tsv"), sep = "\t", quote = FALSE, row.names = FALSE)
}

# Verify the R types and changed cells independently of the comparison script.
faithful_metadata <- colData(control)
stopifnot(is.ordered(faithful_metadata$grade),
          identical(levels(faithful_metadata$grade), c("low", "middle", "high", "unused")),
          identical(as.character(faithful_metadata["cell-3", "review"]), "NA"),
          is.na(faithful_metadata["cell-1", "review"]),
          identical(as.character(faithful_metadata["cell-4", "review"]), ""))
flat_metadata <- colData(flat)
stopifnot(is.integer(flat_metadata$donor_code),
          identical(flat_metadata["cell-3", "donor_code"], 1L),
          is.na(flat_metadata["cell-3", "review"]),
          is.character(flat_metadata$grade))
stopifnot(identical(as.character(colData(legacy)["cell-1", "grade"]), "middle"),
          identical(as.character(colData(legacy)["cell-4", "grade"]), "middle"))

write_snapshot("after-control", control)
write_snapshot("after-flat", flat)
write_snapshot("after-legacy", legacy)
writeLines(c(R.version.string, paste("SummarizedExperiment", packageVersion("SummarizedExperiment"))),
           "r-versions.txt")
message("PASS: independent R class, identity, level, and missingness checks")
