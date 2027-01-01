resource "proxmox_hardware_mapping_pci" "gt710" {
  provider = bpg
  name     = "gt710"

  map = [{
    node         = "pve-x570"
    path         = "0000:04:00.0"
    id           = "10de:128b"
    subsystem_id = "10de:118b"
    iommu_group  = 24
  }]
}

import {
  to = proxmox_hardware_mapping_pci.gt710
  id = "gt710"
}

resource "proxmox_hardware_mapping_pci" "earthsoft_pt3" {
  provider = bpg
  name     = "earthsoft_pt3"

  map = [{
    node         = "pve-b550m"
    path         = "0000:05:00.0"
    id           = "1172:4c15"
    subsystem_id = "ee8d:0368"
    iommu_group  = 0
  }]
}

import {
  to = proxmox_hardware_mapping_pci.earthsoft_pt3
  id = "earthsoft_pt3"
}

resource "proxmox_hardware_mapping_pci" "gt1030" {
  provider = bpg
  name     = "gt1030"

  map = [{
    node         = "pve-b550m"
    path         = "0000:07:00"
    id           = "10de:1d01"
    subsystem_id = "1462:8c98"
    iommu_group  = 2
  }]
}

import {
  to = proxmox_hardware_mapping_pci.gt1030
  id = "gt1030"
}

resource "proxmox_hardware_mapping_pci" "jmicron_scsi_controller" {
  provider = bpg
  name     = "jmicron_scsi_controller"

  map = [{
    node         = "pve-x570"
    path         = "0000:06:00.0"
    id           = "197b:0585"
    subsystem_id = "197b:0000"
    iommu_group  = 26
  }]
}

import {
  to = proxmox_hardware_mapping_pci.jmicron_scsi_controller
  id = "jmicron_scsi_controller"
}
