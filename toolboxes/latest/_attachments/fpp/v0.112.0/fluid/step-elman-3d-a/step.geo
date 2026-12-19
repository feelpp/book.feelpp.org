// Adapted from the Feel++ step-elmann-2009.geo by Christophe Prud’homme.
// Split the ledge, riser and floor from the other walls for mesh adaptation.
h=0.25;
L=5;
W=1;
Point(1) = {-1, -1, 0, h};
Point(2) = {0, -1, 0, h};
Point(3) = {L, -1, 0, h};
Point(4) = {L, 0, 0, h};
Point(5) = {L, 1, 0, h};
Point(6) = {0, 1, 0, h};
Point(7) = {-1, 1, 0, h};
Point(8) = {-1, 0, 0, h};
Point(9) = {0, 0, 0, h};
Line(1) = {8, 9};
Line(2) = {9, 2};
Line(3) = {2, 3};
Line(4) = {3, 4};
Line(5) = {4, 5};
Line(6) = {5, 6};
Line(7) = {6, 7};
Line(8) = {7, 8};
Line Loop(9) = {6, 7, 8, 1, 2, 3, 4, 5};
Plane Surface(10) = {9};

Extrude {0, 0, W} {
  Surface{10};
}
Physical Surface("inlet") = {31};
Physical Surface("outlet") = {51, 47};
Physical Surface("stepwall") = {35, 39, 43};
Physical Surface("wall") = {23, 10, 52, 27};
Physical Volume("fluid") = {1};
