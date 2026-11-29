# Run at repository root with input.h5ad output.rds output.json as arguments.
args <- commandArgs(trailingOnly = TRUE)
if (length(args) != 3L) stop("Usage: Rscript integrations/replay_anndatar.R fixture.h5ad output.rds output.json")
source("integrations/export_r_obs.R")

object <- anndataR::read_h5ad(args[1L], as = "SingleCellExperiment")
stopifnot(inherits(object, "SingleCellExperiment"), nrow(object) == 0L)
saveRDS(object, args[2L])
artifact_hash <- unname(tools::sha256sum(args[2L]))
dependencies <- c("anndataR", "rhdf5", "SingleCellExperiment")
versions <- setNames(lapply(dependencies, function(package) as.character(utils::packageVersion(package))),
                     dependencies)
snapshot <- cellmeta_snapshot(object, native_sha256 = artifact_hash, extra_versions = versions)
writeLines(enc2utf8(snapshot), args[3L], useBytes = TRUE)
