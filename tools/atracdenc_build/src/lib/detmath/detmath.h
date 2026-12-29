/*
 * detmath.h - sin, cos, sinf, cosf, atan, log10, pow and exp2f from detmath.c in the place of the C library's, so that every system
 * makes the same .at3 files. Included before every source (-include). sqrt, fabs, floor and lrint are exact everywhere;
 * another function of the C library must not be used without a version in detmath.c: the names below stop the compiler.
 */
#ifndef DETMATH_H
#define DETMATH_H
#ifndef _USE_MATH_DEFINES
#define _USE_MATH_DEFINES      /* M_PI on Windows: this is the first to include math.h */
#endif
#ifdef __cplusplus
#include <cmath>
#include <complex>
#include <random>
extern "C" {
#else
#include <math.h>
#endif
double dm_sin(double);
double dm_cos(double);
float dm_sinf(float);
float dm_cosf(float);
double dm_atan(double);
double dm_log10(double);
double dm_pow(double, double);
float dm_exp2f(float);
#ifdef __cplusplus
}
/* C++'s overloads: float in, float out */
inline float dm_sin(float x) { return dm_sinf(x); }
inline float dm_cos(float x) { return dm_cosf(x); }
inline float dm_log10(float x) { return (float)dm_log10((double)x); }
inline double dm_pow(int x, double y) { return dm_pow((double)x, y); }
inline double dm_pow(double x, int y) { return dm_pow(x, (double)y); }
float dm_atan(float) = delete;
float dm_pow(float, float) = delete;
namespace std { using ::dm_sin; using ::dm_cos; using ::dm_atan; using ::dm_log10; using ::dm_pow; }
#endif
#ifndef DETMATH_C
#define sin dm_sin
#define cos dm_cos
#define sinf dm_sinf
#define cosf dm_cosf
#define atan dm_atan
#define log10 dm_log10
#define pow dm_pow
#define tan detmath_has_no_tan
#define tanf detmath_has_no_tanf
#define exp detmath_has_no_exp
#define expf detmath_has_no_expf
#define exp2 detmath_has_no_exp2
#define exp2f dm_exp2f
#define log detmath_has_no_log
#define logf detmath_has_no_logf
#define log2 detmath_has_no_log2
#define log2f detmath_has_no_log2f
#define log10f detmath_has_no_log10f
#define powf detmath_has_no_powf
#define atanf detmath_has_no_atanf
#define atan2 detmath_has_no_atan2
#define atan2f detmath_has_no_atan2f
#define asin detmath_has_no_asin
#define asinf detmath_has_no_asinf
#define acos detmath_has_no_acos
#define acosf detmath_has_no_acosf
#define sinh detmath_has_no_sinh
#define sinhf detmath_has_no_sinhf
#define cosh detmath_has_no_cosh
#define coshf detmath_has_no_coshf
#define tanh detmath_has_no_tanh
#define tanhf detmath_has_no_tanhf
#define asinh detmath_has_no_asinh
#define asinhf detmath_has_no_asinhf
#define acosh detmath_has_no_acosh
#define acoshf detmath_has_no_acoshf
#define atanh detmath_has_no_atanh
#define atanhf detmath_has_no_atanhf
#define hypot detmath_has_no_hypot
#define hypotf detmath_has_no_hypotf
#define cbrt detmath_has_no_cbrt
#define cbrtf detmath_has_no_cbrtf
#define expm1 detmath_has_no_expm1
#define expm1f detmath_has_no_expm1f
#define log1p detmath_has_no_log1p
#define log1pf detmath_has_no_log1pf
#define fma detmath_has_no_fma
#define fmaf detmath_has_no_fmaf
#define tgamma detmath_has_no_tgamma
#define tgammaf detmath_has_no_tgammaf
#define lgamma detmath_has_no_lgamma
#define lgammaf detmath_has_no_lgammaf
#define erf detmath_has_no_erf
#define erff detmath_has_no_erff
#define sincos detmath_has_no_sincos
#define sincosf detmath_has_no_sincosf
#define __sincos detmath_has_no___sincos
#define __sincosf detmath_has_no___sincosf
#endif
#endif
