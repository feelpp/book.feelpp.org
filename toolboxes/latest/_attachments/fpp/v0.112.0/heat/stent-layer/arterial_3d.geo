// Axial tracer transport in a circular lumen. All lengths are in metres.
// The four wall blocks share their inner edges with an unstructured disk.
radius = 1e-3;
inner = 8e-4;
dz = 2.5e-4;
wallIntervals = 18;
growth = 1.34;
Point(1) = {0,0,0,1.35e-4};
For i In {0:3}
  theta = i*Pi/2;
  Point(2+i) = {radius*Cos(theta),radius*Sin(theta),0,1e-4};
  Point(6+i) = {inner*Cos(theta),inner*Sin(theta),0,1.35e-4};
EndFor
For i In {0:3}
  j = (i+1)%4;
  Circle(1+i) = {2+i,1,2+j};
  Circle(5+i) = {6+i,1,6+j};
  Line(9+i) = {2+i,6+i};
EndFor
Transfinite Curve{1:8} = 17;
Transfinite Curve{9:12} = wallIntervals+1 Using Progression growth;
For i In {0:3}
  j=(i+1)%4;
  Curve Loop(1+i) = {1+i,9+j,-(5+i),-(9+i)};
  Plane Surface(1+i) = {1+i};
  Transfinite Surface{1+i};
EndFor
Curve Loop(5) = {5:8};
Plane Surface(5) = {5};

// For each quadrangle, the first lateral surface follows its outer arc.
// Preserve the two flux jumps and 36 axial intervals. First cells straddling a jump are 3 micrometres wide.
a[] = Extrude {0,0,6*dz} {
  Surface{1:5}; Layers{{1,1,1,1,1,1,1}, {0.566666666667,0.826,0.938,0.978,0.992666666667,0.998,1}};
};
b[] = Extrude {0,0,24*dz} {
  Surface{a[0],a[6],a[12],a[18],a[24]}; Layers{{1,1,1,1,1,1,10,1,1,1,1,1,1}, {0.0005,0.001833333333,0.0055,0.0155,0.0435,0.108333333333,0.891666666667,0.9565,0.9845,0.9945,0.998166666667,0.9995,1}};
};
c[] = Extrude {0,0,6*dz} {
  Surface{b[0],b[6],b[12],b[18],b[24]}; Layers{{1,1,1,1,1,1,1}, {0.002,0.007333333333,0.022,0.062,0.174,0.433333333333,1}};
};
Physical Volume("Fluid") = {a[1],a[7],a[13],a[19],a[25], b[1],b[7],b[13],b[19],b[25], c[1],c[7],c[13],c[19],c[25]};
Physical Surface("inflow") = {1:5};
Physical Surface("outflow") = {c[0],c[6],c[12],c[18],c[24]};
Physical Surface("artery") = {a[2],a[8],a[14],a[20], c[2],c[8],c[14],c[20]};
Physical Surface("stent") = {b[2],b[8],b[14],b[20]};
