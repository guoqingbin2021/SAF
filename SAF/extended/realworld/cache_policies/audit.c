/* GNU link wrappers count successful upstream predictions and booster creation.
   Both return the unmodified library return value. */
#include <stdbool.h>
#include <stdio.h>
#include "S4FIFO_predictor.h"
/* Opaque handles from LightGBM's public C ABI. */
typedef void *DatasetHandle;
typedef void *BoosterHandle;

static int s4_attempts, s4_predictions, boosters;
bool __real_s4fifo_predict_auto(const S4FIFO_feature_vector_t *, const char *, S4FIFOConfigEntry *);
int __real_LGBM_BoosterCreate(const DatasetHandle, const char *, BoosterHandle *);

bool __wrap_s4fifo_predict_auto(const S4FIFO_feature_vector_t *fv, const char *path,
                                S4FIFOConfigEntry *config) {
    ++s4_attempts;
    bool ok = __real_s4fifo_predict_auto(fv, path, config);
    s4_predictions += ok;
    return ok;
}

int __wrap_LGBM_BoosterCreate(const DatasetHandle data, const char *parameters, BoosterHandle *out) {
    int code = __real_LGBM_BoosterCreate(data, parameters, out);
    boosters += code == 0;
    return code;
}

void write_policy_audit(void) {
    fprintf(stderr, "SAF_POLICY_AUDIT %d %d %d\n", s4_attempts, s4_predictions, boosters);
}
