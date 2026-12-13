---
name: choosing-a-model
description: How to go from what the user says of their data (peaks on a background, a decay, a step, a law they name, a formula of their own) to a model on one line, and what to do when the first fit goes wrong. Use before writing the `model` of a job, and again when a fit comes back with a warning or at the wrong place.
---

# Choosing a model

The application fits whatever model it is given, and "converged" only means the
descent stopped. Which model is fitted is your choice, and the user must be able
to read it in your answer. This is the order to make it in.

## 1. What is known before any fit

Ask the request, then the file, in that order:

- **Did the user name a law?** ("a Lorentzian", "Arrhenius", "a stretched
  exponential".) Then that is the model. `query_memory` with the name, and copy
  the function's name from `written as`. Do not substitute a relative you find
  more suitable; say so if you think one is, and fit what was asked.
- **Did the user give a formula?** Write it as a custom component,
  `u:{…}(…)`, with every parameter named and started.
- **Otherwise, what does the user say the curve looks like**, or what is the
  measurement? Peaks, a decay, a rise to a plateau, an oscillation. Ask the
  memory by that description, one question per shape.

You cannot see the data. The first lines of the file tell you its columns, not
its shape. If nothing says what the curve is, ask the caller rather than guess:
"one peak or several, on a flat or a sloping background?" is one question.

## 2. Start with the smallest model that could be right

- One component per thing the user named, plus a background if the signal does
  not go to zero: `bg:constant`, or `bg:linear` when it slopes.
- **Names only, no numbers.** Asymille reads the starting values from the data.
- For peaks: `gaussian` when the width is the instrument's, `lorentzian` when
  it is a lifetime or a resonance, `voigt` or `pseudo_voigt` when both matter.
  If the user does not know, fit `gaussian` and `lorentzian` as two jobs and
  compare (§4).

## 3. Read the fit before believing it

In `read_result`, in this order:

1. **Was it refused, or did it not converge?** Then there is no result.
2. **The warnings**, each word for word. They name the parameter at fault.
3. **Where the curve went.** `read_result` gives the range of y of the data and
   of the fitted curve as drawn. A fitted curve that stays flat while the data
   has a peak, or a `center` outside the range of x, is a fit at the wrong
   place — whatever R² says.
4. **The uncertainties.** A parameter whose uncertainty is as large as its
   value is not determined: the model has one parameter too many for these data.

## 4. When it is wrong

| what you see | what to try, as a NEW job |
|---|---|
| the curve sits on a smaller peak, or on noise | restrict the range (`x_from`, `x_to`) to the peak, or write the centre: `center~1516` |
| two peaks asked, both landed on the same one | start each: `p1:gaussian(center~4) + p2:gaussian(center~6.5)` |
| "… and … are almost perfectly correlated" | fix one of the two (`sigma=…`) or tie them; for a `voigt`, fix `gamma` or `sigma` |
| "… ended on its bound" | the bound is shaping the fit: remove it, or say the value is the bound, not a result |
| "… is not determined by the data" | drop that component, or fix that parameter |
| reduced χ² far above 1, with error bars | the model does not describe the data: add the missing component, never widen the error bars |
| residual structure the user points at | one more component, then compare by AIC/BIC |

**Comparing two models**: same file, same columns, same range, same weights.
The lower AIC (or BIC, which punishes extra parameters harder) is the one the
data support. A difference under about 2 is no preference: say so. Never choose
by R² alone, which only goes up as parameters are added.

## 5. When to stop

- After three jobs on the same data without a clean fit, report the best one
  with its warnings, what was tried, and what you would need to know.
- A model with more free parameters than a few per feature of the curve is a
  description, not a measurement: say that, do not present its parameters as
  physical quantities.
- What this pack cannot do (several files, a global fit, a measured response,
  errors on x) is said as such. Asymille's own page does those.
