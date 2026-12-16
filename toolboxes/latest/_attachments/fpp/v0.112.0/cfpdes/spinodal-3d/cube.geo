// Use a uniform Cartesian grid divided into simplices.
n = 16;
h = 1/n;
Point(1) = {0, 0, 0, h};
Point(2) = {1, 0, 0, h};
Point(3) = {1, 1, 0, h};
Point(4) = {0, 1, 0, h};
Line(1) = {1, 2};
Line(2) = {2, 3};
Line(3) = {3, 4};
Line(4) = {4, 1};
Line Loop(1) = {1, 2, 3, 4};
Plane Surface(1) = {1};
Transfinite Curve {1:4} = n+1;
Transfinite Surface {1} Alternate;
cube[] = Extrude {0, 0, 1} { Surface{1}; Layers{n}; };
Physical Surface("Walls") = {1, cube[0], cube[2], cube[3], cube[4], cube[5]};
Physical Volume("Omega") = {cube[1]};
