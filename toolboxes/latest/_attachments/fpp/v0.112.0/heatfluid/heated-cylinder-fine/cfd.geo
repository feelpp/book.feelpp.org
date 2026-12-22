h=0.0375;
myhext=h;
myhprecis=myhext/5.;
Long=2.5;
Haut=0.41;
Circle_xc=0.2;
Circle_yc=0.2;
lgstruct=0.35101;
hstruct=0.02;
Circle_radius=0.05;
//Circle_r=;
Point(1) = {0., 0., 0., myhext};
Point(2) = {Long, 0., 0., myhext};
Point(3) = {Long, Haut, 0., myhext};
Point(4) = {0., Haut, 0., myhext};
Line(1) = {1, 2};
Line(2) = {2, 3};
Line(3) = {3, 4};
Line(4) = {4, 1};
Point(5) = {Circle_xc, Circle_yc, 0., myhprecis};
Point(6) = {0.6-lgstruct,0.19,0.,myhprecis};
Point(7) = {0.6-lgstruct,0.19+hstruct,0.,myhprecis};
Point(8) = {Circle_xc-Circle_radius,Circle_yc,0.,myhprecis};
Circle(5) = {7, 5, 8};
Circle(6) = {8, 5, 6};
Point(9) = {0.6,0.19,0.,myhprecis};
Point(10) = {0.6,0.19+hstruct,0.,myhprecis};

Point(11) = {0.6,0.19+hstruct/2.,0,myhprecis};
Point(12) = {1.5,0.19+hstruct/2.,0,myhprecis*3.};

Line(7) = {6, 9};
Line(8) = {9, 11};
Line(9) = {11, 10};
Line(10) = {10, 7};
Line(11) = {11, 12};


// surface fluid
Line Loop(11) = {3, 4, 1, 2};
Line Loop(12) = {5, 6, 7, 8, 9, 10,11,-11};
Plane Surface(1) = {11, 12};


Physical Line("line-downstream") = {11};

Physical Line("inlet") = {4};
Physical Line("outlet") = {2};
Physical Line("wall1") = {1,3};
Physical Line("wall2") = {5,6,7,8,9,10};

Physical Surface("Fluid") = {1};

// Keep one conforming mesh for all saved times.
// Resolve the obstacle, prescribed inlet Gaussian and wake.
Mesh.MeshSizeExtendFromBoundary = 0;
Field[1] = Distance;
Field[1].CurvesList = {5,6,7,8,9,10};
Field[1].Sampling = 150;
Field[2] = Threshold;
Field[2].InField = 1;
Field[2].DistMin = 0.008;
Field[2].DistMax = 0.12;
Field[2].SizeMin = h/5;
Field[2].SizeMax = h;
Field[3] = Box;
Field[3].VIn = h/2.5;
Field[3].VOut = h;
Field[3].XMin = 0;
Field[3].XMax = 1.65;
Field[3].YMin = 0.10;
Field[3].YMax = 0.30;
Field[3].Thickness = 0.04;
Field[4] = Box;
Field[4].VIn = h/5;
Field[4].VOut = h;
Field[4].XMin = 0;
Field[4].XMax = 0.12;
Field[4].YMin = 0.135;
Field[4].YMax = 0.265;
Field[4].Thickness = 0.02;
Field[5] = Min;
Field[5].FieldsList = {2,3,4};
Background Field = 5;
Mesh.Algorithm = 6;
