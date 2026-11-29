# Source this file and call cellmeta_snapshot() on a trusted, already-open object.
cellmeta_snapshot <- function(object, columns = NULL, native_sha256 = NULL, extra_versions = list()) {
  if (!requireNamespace("jsonlite", quietly = TRUE)) {
    stop("The R exporter requires the jsonlite package")
  }
  if (inherits(object, "SummarizedExperiment")) {
    table <- as.data.frame(SummarizedExperiment::colData(object))
    kind <- "bioconductor-coldata"
    package <- "SummarizedExperiment"
  } else if (inherits(object, "Seurat")) {
    table <- object[[]]
    kind <- "seurat-meta-data"
    package <- "SeuratObject"
  } else {
    stop("Expected a SummarizedExperiment (including SCE) or Seurat object")
  }
  ids <- colnames(object)
  valid_id <- function(values) {
    is.character(values) && all(!is.na(values) & nzchar(trimws(values)) &
      !grepl("[[:cntrl:]]", values) & nchar(values, type = "chars") <= 4096L)
  }
  if (nrow(table) == 0L && is.null(ids)) ids <- character()
  if (!valid_id(ids) || length(ids) != nrow(table) || anyDuplicated(ids) || !identical(ids, rownames(table))) {
    stop("Observation names must uniquely match the colData or meta.data row names")
  }
  if (anyDuplicated(names(table))) stop("Source metadata column names must be distinct")
  if (is.null(columns)) columns <- names(table)
  if (!valid_id(columns) || anyDuplicated(columns) || !all(columns %in% names(table))) {
    stop("Requested metadata columns must be distinct literal names")
  }
  if (length(ids) > 100000L || length(columns) > 256L || length(ids) * length(columns) > 1000000L) {
    stop("Metadata exceeds the snapshot size limits")
  }

  spec <- function(name) {
    value <- table[[name]]
    if (is.factor(value)) {
      if (anyNA(levels(value)) || any(nchar(levels(value), type = "chars") > 4096L)) {
        stop(paste("Missing or oversized category level in", name))
      }
      return(list(name = name, kind = "category", ordered = is.ordered(value), levels = as.list(levels(value))))
    }
    if (is.object(value) || !is.null(dim(value))) stop(paste("Unsupported metadata type in", name))
    field_kind <- switch(typeof(value), character = "string", integer = "integer",
                         double = "number", logical = "boolean")
    if (is.null(field_kind)) stop(paste("Unsupported metadata type in", name))
    if (field_kind == "number" && any(is.nan(value) | is.infinite(value))) {
      stop(paste("NaN and infinite metadata numbers are unsupported in", name))
    }
    list(name = name, kind = field_kind)
  }
  specifications <- lapply(columns, spec)
  scalar <- function(value, column_kind) {
    if (is.na(value)) return(NULL)
    if (column_kind == "boolean") return(value)
    if (column_kind == "number") {
      return(trimws(formatC(value, digits = 17L, format = "g", decimal.mark = ".")))
    }
    text <- as.character(value)
    if (nchar(text, type = "chars") > 4096L) stop("Metadata string exceeds 4096 characters")
    text
  }
  observations <- lapply(seq_along(ids), function(index) {
    values <- lapply(seq_along(columns), function(column) {
      scalar(table[[columns[column]]][index], specifications[[column]]$kind)
    })
    list(id = ids[index], values = values)
  })
  versions <- list(R = as.character(getRversion()))
  versions[[package]] <- as.character(utils::packageVersion(package))
  if (length(extra_versions) && (!is.list(extra_versions) || !valid_id(names(extra_versions)) ||
      anyDuplicated(c(names(versions), names(extra_versions))) ||
      !all(vapply(extra_versions, function(value) length(value) == 1L && valid_id(value), logical(1L))))) {
    stop("extra_versions must contain distinct package names and literal version strings")
  }
  versions <- c(versions, extra_versions)
  source <- list(kind = kind, versions = versions)
  if (!is.null(native_sha256)) {
    if (!is.character(native_sha256) || length(native_sha256) != 1L ||
        is.na(native_sha256) || !grepl("^[0-9a-f]{64}$", native_sha256)) {
      stop("native_sha256 must be a lowercase SHA-256 digest")
    }
    source$sha256 <- native_sha256
  }
  result <- jsonlite::toJSON(list(schemaVersion = 1L, source = source, columns = specifications,
                                  observations = observations),
                            auto_unbox = TRUE, null = "null", na = "null", digits = NA)
  if (nchar(enc2utf8(result), type = "bytes") + 1L > 64L * 1024L * 1024L) {
    stop("Serialized snapshot exceeds 64 MiB")
  }
  result
}

if (sys.nframe() == 0L) {
  args <- commandArgs(trailingOnly = TRUE)
  if (length(args) != 2L) stop("Usage: Rscript export_r_obs.R assay-free-fixture.rds sha256")
  # CLI convenience for the repository's trusted assay-free fixtures only.
  object <- readRDS(args[1L])
  if (!inherits(object, "SummarizedExperiment") || length(SummarizedExperiment::assays(object)) != 0L) {
    stop("Use the R function on already-open analysis objects. This command accepts assay-free fixtures only.")
  }
  writeLines(enc2utf8(cellmeta_snapshot(object, native_sha256 = args[2L])), stdout(), useBytes = TRUE)
}
