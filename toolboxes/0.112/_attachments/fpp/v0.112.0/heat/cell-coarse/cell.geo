// Coordinates in micrometres. Reflect this spherical sector across its four side planes.
a = 50;
b = 70;
n = 16;
nr = 20;
q = 1.2996;
Point(1) = {0, 0, 0};
For j In {0:1}
  p = 4*j;
  r = (a+j*(b-a))/Sqrt(3);
  Point(2+p) = {r,-r,-r};
  Point(3+p) = {r, r,-r};
  Point(4+p) = {r, r, r};
  Point(5+p) = {r,-r, r};
  Circle(1+p) = {2+p,1,3+p};
  Circle(2+p) = {3+p,1,4+p};
  Circle(3+p) = {4+p,1,5+p};
  Circle(4+p) = {5+p,1,2+p};
  Curve Loop(1+j) = {1+p,2+p,3+p,4+p};
  Surface(1+j) = {1+j} In Sphere {1};
EndFor
For j In {0:3}
  Line(9+j) = {2+j,6+j};
EndFor
For j In {0:3}
  Curve Loop(3+j) = {j+1, 9+(j+1)%4, -5-j, -9-j};
  Plane Surface(3+j) = {3+j};
EndFor
Surface Loop(1) = {-1,2,3,4,5,6};
Volume(1) = {1};
Transfinite Curve{1:8} = n+1;
Transfinite Curve{9:12} = nr+1 Using Progression q;
Transfinite Surface{1:6};
Transfinite Volume{1} = {2,3,4,5,6,7,8,9};
Physical Volume("fluid") = {1};
Physical Surface("cell-membrane") = {1};
Physical Surface("exterior-walls") = {2};
Physical Surface("symmetry") = {3,4,5,6};
