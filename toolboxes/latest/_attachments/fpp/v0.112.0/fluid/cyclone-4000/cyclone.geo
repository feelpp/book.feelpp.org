// Swift-type cyclone. Dimensions follow J. F. Porter's cycloneV2.geo
// (Girder file 5b1eaaffb0e9570499f66ba9). This fluid volume includes the
// closed lower cup. All coordinates and target mesh sizes are in metres.
SetFactory("OpenCASCADE");
D = 0.01;
h = 0.0015;
eps = 1e-6;
// Cup, neck, cone, barrel and tangential rectangular inlet.
Cylinder(1) = {0, 0, 8*D, 0, 0, D, 0.5*D};
Cylinder(2) = {0, 0, 9*D, 0, 0, 0.5*D, 0.2*D};
Cone(3) = {0, 0, 9.5*D, 0, 0, 2.5*D, 0.2*D, 0.5*D};
Cylinder(4) = {0, 0, 12*D, 0, 0, 1.425*D, 0.5*D};
Box(5) = {0.29*D, -1.25*D, 12.96*D, 0.21*D, 1.25*D, 0.44*D};
body() = BooleanUnion{ Volume{1}; Delete; }{ Volume{2:5}; Delete; };
// Remove the outer envelope of the vortex finder before filling its bore.
Cylinder(7) = {0, 0, 12.9*D, 0, 0, 0.75*D, 0.275*D};
shell() = BooleanDifference{ Volume{body()}; Delete; }{ Volume{7}; Delete; };
Cylinder(8) = {0, 0, 12.9*D, 0, 0, 0.75*D, 0.2*D};
Disk(80) = {0, 0, 13.65*D, 0.2*D, 0.2*D};
bend() = Extrude {{0, 1, 0}, {0.6*D, 0, 13.65*D}, Pi/2} { Surface{80}; };
Cylinder(10) = {0.6*D, 0, 14.25*D, 0.25*D, 0, 0, 0.2*D};
water() = BooleanUnion{ Volume{shell()}; Delete; }{ Volume{8, bend(1), 10}; Delete; };
inflow() = Surface In BoundingBox {-D, -1.25*D-eps, 12*D, D, -1.25*D+eps, 14*D};
exitPort() = Surface In BoundingBox {0.85*D-eps, -D, 13*D, 0.85*D+eps, D, 15*D};
walls() = Boundary{ Volume{water()}; };
For i In {0:#walls()-1}
  walls(i) = Abs(walls(i));
EndFor
walls() -= {inflow(), exitPort()};
Physical Volume("internal_volume") = {water()};
Physical Surface("inlet") = {inflow()};
Physical Surface("gas_outlet") = {exitPort()};
Physical Surface("wall") = {walls()};
MeshSize { PointsOf{ Volume{water()}; } } = h;
MeshSize { PointsOf{ Surface{inflow()}; } } = h/2;
Mesh.MinimumCirclePoints = 12;
Mesh.MshFileVersion = 2.2;
