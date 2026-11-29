# Exercise the released exporter with genuine SeuratObject objects.
args <- commandArgs(trailingOnly = TRUE)
stopifnot(length(args) %in% c(3L, 4L))
source(args[[1L]])
h5ad <- args[[2L]]
root <- args[[3L]]
convert_h5ad <- length(args) == 4L && identical(args[[4L]], "--convert")
stopifnot(length(args) == 3L || convert_h5ad)
ids <- c("O-03", "O-01", "O-04", "O-02")
features <- c("F-001", "F-002", "F-003")
counts <- Matrix::Matrix(matrix(c(1, 0, 2, 0, 3, 1, 2, 0, 0, 1, 1, 0), 3L,
                                dimnames = list(features, ids)), sparse = TRUE)
metadata <- data.frame(
  donor_code = c("001", "010", "002", "001"),
  review = c("NA", NA_character_, "", "reviewed"),
  grade = ordered(c("low", "high", "high", NA_character_), levels = c("low", "middle", "high", "unused")),
  accepted = c(TRUE, FALSE, NA, TRUE),
  row.names = ids
)
columns <- names(metadata)

write_json <- function(text, path) {
  handle <- file(path, open = "wb")
  on.exit(close(handle))
  writeBin(charToRaw(paste0(enc2utf8(text), "\n")), handle)
}

observe <- function(name, object, packages = character()) {
  stopifnot(inherits(object, "Seurat"))
  artifact <- file.path(root, paste0(name, ".rds"))
  saveRDS(object, artifact)
  stored <- readRDS(artifact)
  stopifnot(identical(colnames(stored), rownames(stored[[]])),
            all(columns %in% colnames(stored[[]])))
  versions <- setNames(lapply(packages, function(pkg) as.character(packageVersion(pkg))), packages)
  snapshot <- cellmeta_snapshot(stored, columns = columns, native_sha256 = unname(tools::sha256sum(artifact)),
                                extra_versions = versions)
  write_json(snapshot, file.path(root, paste0(name, ".json")))
  stored
}

baseline <- SeuratObject::CreateSeuratObject(counts = counts, meta.data = metadata)
stored <- observe("native-before", baseline)
stopifnot(identical(colnames(stored), ids), identical(stored[[]][, columns], metadata))
new_order <- c("O-02", "O-03", "O-01", "O-04")
native <- SeuratObject::CreateSeuratObject(counts = counts[, new_order], meta.data = metadata[new_order, , drop = FALSE])
stored <- observe("typed-reorder", native)
stopifnot(identical(colnames(stored), new_order), identical(stored[[]][, columns], metadata[new_order, , drop = FALSE]))

# Deliberate lossy conversion in the candidate metadata, separate from anndataR.
lossy <- metadata
lossy$donor_code <- as.integer(lossy$donor_code)
lossy$review[lossy$review %in% "NA"] <- NA_character_
native_lossy <- SeuratObject::CreateSeuratObject(counts = counts, meta.data = lossy)
stored <- observe("lossy", native_lossy)
stopifnot(identical(stored[[]][, columns], lossy), is.na(stored[[]]["O-03", "review"]),
          identical(stored[[]]["O-03", "donor_code"], 1L))

packages <- c("SeuratObject", "Matrix", "jsonlite")
if (convert_h5ad) {
  converter_packages <- c("anndataR", "rhdf5", "Seurat")
  converted <- anndataR::read_h5ad(h5ad, as = "Seurat", x_mapping = "counts",
                                  object_metadata_mapping = columns)
  stored <- observe("converted", converted, converter_packages)
  stopifnot(identical(colnames(stored), ids),
            identical(as.matrix(SeuratObject::LayerData(stored, layer = "counts")), as.matrix(counts)))
  packages <- c(packages, converter_packages)
}
versions <- setNames(lapply(packages, function(pkg) as.character(packageVersion(pkg))), packages)
write_json(jsonlite::toJSON(c(list(R = as.character(getRversion())), versions), auto_unbox = TRUE),
           file.path(root, "r-versions.json"))
