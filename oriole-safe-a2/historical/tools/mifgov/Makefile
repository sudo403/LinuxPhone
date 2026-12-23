# Probebau als externes Modul (zum Abstimmen auf dem laufenden Handy); im Kernel
# liegt dieselbe Datei unter drivers/soc/samsung/gs101-mif.c
obj-m := gs101_mif.o
gs101_mif-y := gs101-mif.o
ccflags-y := -DGS101_MIF_EXTERN
