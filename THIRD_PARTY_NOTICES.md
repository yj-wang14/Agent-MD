# Third-party notices

LAMMPS, ClayCode, its unit-cell libraries and GROMACS are not bundled here.
A separate archive provides selected simulation states as LAMMPS binary restart examples.

## ClayFF coefficients

The [study coefficient file](campaigns/montmorillonite_desorption/templates/clayff-paper-2021)
is distributed separately from the MIT-licensed software under
[CC BY-NC 4.0](https://creativecommons.org/licenses/by-nc/4.0/).
For noncommercial reuse, credit the authors, link to the source and license,
and indicate changes. The file is provided without warranty.

Source: Randall T. Cygan, Jeffery A. Greathouse and Andrey G. Kalinichev (2021),
“Advances in Clayff Molecular Simulation of Layered and Nanoporous Materials
and Their Aqueous Interfaces,” ACS Publications,
[Supporting Information](https://doi.org/10.1021/acs.jpcc.1c04600.s001),
“Clayff for LAMMPS,” pp. S7–S8. See the
[publisher's license record](https://api.figshare.com/v2/articles/15036324).

The study file adapts the LAMMPS example: it uses the pair and harmonic
bond and angle coefficients, omits the alternative Morse bonds, numbers
chloride as type 24 instead of 27, and changes formatting. The file here is
the one used for model preparation, not a transcription of Tables S1–S2.
For the original force field, see [Cygan, Liang and Kalinichev (2004)](https://doi.org/10.1021/jp0363287).

## SPC/E water

The included SPC/E topology files are illustrative LAMMPS molecule templates. Users should cite the original SPC/E water model publication, verify the atom, bond, angle, charge, and type mappings for their systems, and comply with any requirements applicable to their scientific use.

Original SPC/E water model reference:

H. J. C. Berendsen, J. R. Grigera, and T. P. Straatsma, “The missing term in effective pair potentials,” *The Journal of Physical Chemistry* **91**(24), 6269–6271 (1987). https://doi.org/10.1021/j100308a038
